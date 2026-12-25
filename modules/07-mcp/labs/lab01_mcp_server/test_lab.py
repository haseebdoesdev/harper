import asyncio
import sys

import pytest
from mcp import Client, MCPError, StdioServerParameters
from mcp.types import ElicitResult

RUNBOOKS = {
    "database-failover": "# Database failover\n\nPromote the replica when the primary is down.",
    "disk-full": "# Disk full\n\nRotate logs. Never delete the database write-ahead log.",
}


def use(lab, scenario, *, answer=None):
    """Run `scenario(client, store)` against a fresh server. Returns (result, questions asked)."""
    questions = []

    async def on_ask(context, params):
        questions.append(params.message)
        return answer

    async def go():
        store = lab.IncidentStore()
        server = lab.build_server(dict(RUNBOOKS), store)
        callback = on_ask if answer else None
        async with Client(server, elicitation_callback=callback) as client:
            return await scenario(client, store)

    return asyncio.run(go()), questions


def call(lab, name, args, **kwargs):
    async def scenario(client, store):
        return await client.call_tool(name, args)

    return use(lab, scenario, **kwargs)[0]


def test_load_runbooks_keys_by_slug(lab, tmp_path):
    (tmp_path / "b-two.md").write_text("# Two\n\nbody")
    (tmp_path / "a-one.md").write_text("# One\n\nbody")
    (tmp_path / "notes.txt").write_text("ignore me")
    loaded = lab.load_runbooks(tmp_path)
    assert list(loaded) == ["a-one", "b-two"]
    assert lab.title_of(loaded["b-two"]) == "Two"


def test_tools_are_described_for_the_model(lab):
    async def scenario(client, store):
        return {t.name: t for t in (await client.list_tools()).tools}

    tools, _ = use(lab, scenario)
    assert set(tools) == {"search_runbooks", "open_incident", "close_incident"}
    for t in tools.values():
        assert t.description, f"{t.name} needs a docstring"
        for name, schema in t.input_schema["properties"].items():
            assert "description" in schema, f"{t.name}.{name} needs a Field description"
        assert t.output_schema, f"{t.name} should return a pydantic model"
    assert tools["search_runbooks"].annotations.read_only_hint is True
    severity = tools["open_incident"].input_schema["properties"]["severity"]
    assert severity["enum"] == ["sev1", "sev2", "sev3"]
    # The confirmation comes from a person. The model must not see it or fill it in.
    assert set(tools["close_incident"].input_schema["properties"]) == {"incident_id", "resolution"}


def test_search_ranks_and_limits(lab):
    result = call(lab, "search_runbooks", {"query": "Database replica"})
    slugs = [m["slug"] for m in result.structured_content["matches"]]
    assert slugs == ["database-failover", "disk-full"]
    result = call(lab, "search_runbooks", {"query": "database replica", "limit": 1})
    assert len(result.structured_content["matches"]) == 1
    assert call(lab, "search_runbooks", {"query": "zebra"}).structured_content == {"matches": []}


@pytest.mark.parametrize("args", [{"query": ""}, {"query": "disk", "limit": 0}, {}])
def test_search_rejects_bad_arguments_with_a_readable_error(lab, args):
    result = call(lab, "search_runbooks", args)
    assert result.is_error
    assert "validation error" in result.content[0].text


def test_open_incident_stores_it(lab):
    async def scenario(client, store):
        args = {"title": "Disk is full", "severity": "sev2", "runbook": "disk-full"}
        return await client.call_tool("open_incident", args), store

    (result, store), _ = use(lab, scenario)
    assert result.structured_content["id"] == "INC-1"
    assert store.incidents["INC-1"].runbook == "disk-full"


def test_unknown_runbook_error_tells_the_model_what_exists(lab):
    async def scenario(client, store):
        args = {"title": "Disk is full", "severity": "sev2", "runbook": "disk"}
        return await client.call_tool("open_incident", args), store

    (result, store), _ = use(lab, scenario)
    assert result.is_error
    assert "disk-full" in result.content[0].text, "raise ToolError: other messages are hidden"
    assert not store.incidents, "validate before you write"


def test_resources(lab):
    async def scenario(client, store):
        index = await client.read_resource("runbook://index")
        one = await client.read_resource("runbook://disk-full")
        templates = (await client.list_resource_templates()).resource_templates
        with pytest.raises(MCPError) as missing:
            await client.read_resource("runbook://nope")
        return index, one, templates, missing.value

    (index, one, templates, missing), _ = use(lab, scenario)
    assert "database-failover" in index.contents[0].text and "Disk full" in index.contents[0].text
    assert one.contents[0].text == RUNBOOKS["disk-full"]
    assert one.contents[0].mime_type == "text/markdown"
    assert [t.uri_template for t in templates] == ["runbook://{slug}"]
    assert missing.code == -32602, "raise ResourceNotFoundError"


def test_prompt_includes_the_symptom(lab):
    async def scenario(client, store):
        return await client.get_prompt("triage", {"symptom": "checkout is slow"})

    result, _ = use(lab, scenario)
    assert "checkout is slow" in result.messages[0].content.text


def close_after_opening(severity):
    async def scenario(client, store):
        await client.call_tool("open_incident", {"title": "It broke", "severity": severity})
        args = {"incident_id": "INC-1", "resolution": "Restarted it"}
        return await client.call_tool("close_incident", args), store.incidents["INC-1"]

    return scenario


def test_sev2_closes_without_asking(lab):
    (result, incident), questions = use(
        lab, close_after_opening("sev2"), answer=ElicitResult(action="decline")
    )
    assert not result.is_error and questions == []
    assert (incident.status, incident.resolution) == ("closed", "Restarted it")


def test_sev1_asks_a_person_and_closes_on_yes(lab):
    yes = ElicitResult(action="accept", content={"confirm": True})
    (result, incident), questions = use(lab, close_after_opening("sev1"), answer=yes)
    assert len(questions) == 1 and "INC-1" in questions[0]
    assert not result.is_error and incident.status == "closed"


@pytest.mark.parametrize(
    "answer",
    [
        ElicitResult(action="accept", content={"confirm": False}),
        ElicitResult(action="decline"),
        ElicitResult(action="cancel"),
    ],
)
def test_sev1_stays_open_on_anything_but_yes(lab, answer):
    (result, incident), _ = use(lab, close_after_opening("sev1"), answer=answer)
    assert result.is_error and incident.status == "open"


def test_sev1_cannot_be_closed_by_a_client_that_cannot_ask(lab):
    async def scenario(client, store):
        await client.call_tool("open_incident", {"title": "It broke", "severity": "sev1"})
        with pytest.raises(MCPError):
            await client.call_tool(
                "close_incident", {"incident_id": "INC-1", "resolution": "Done!"}
            )
        return store.incidents["INC-1"].status

    assert use(lab, scenario)[0] == "open"


def test_closing_an_unknown_incident(lab):
    result = call(lab, "close_incident", {"incident_id": "INC-9", "resolution": "Fixed it"})
    assert result.is_error and "INC-9" in result.content[0].text


def test_serves_over_stdio(lab):
    async def go():
        launch = StdioServerParameters(command=sys.executable, args=[lab.__file__, "--serve"])
        async with Client(launch) as client:
            return await client.call_tool("search_runbooks", {"query": "replica"})

    result = asyncio.run(go())
    assert result.structured_content["matches"][0]["slug"] == "database-failover"
