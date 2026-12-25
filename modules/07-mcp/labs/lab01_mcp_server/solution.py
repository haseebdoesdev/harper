"""An MCP server for an on-call desk: runbooks to read, incidents to open and close.

python solution.py           run a demo client against the server, in memory
python solution.py --serve   serve over stdio, for a real MCP host to launch

There is no `from __future__ import annotations` here: the SDK reads annotations when a
tool is registered, and cannot resolve names that are local to `build_server`.
"""

import asyncio
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.server.mcpserver.resolve import Elicit, Resolve
from mcp.types import ElicitResult, ToolAnnotations
from pydantic import BaseModel, Field

RUNBOOKS = Path(__file__).parent / "runbooks"
Severity = Literal["sev1", "sev2", "sev3"]


class RunbookMatch(BaseModel):
    slug: str
    title: str
    score: int = Field(description="How many of the query's words the runbook contains")


class SearchResults(BaseModel):
    matches: list[RunbookMatch]


class Incident(BaseModel):
    id: str
    title: str
    severity: Severity
    runbook: str | None = None
    status: Literal["open", "closed"] = "open"
    resolution: str | None = None


class Confirmation(BaseModel):
    confirm: bool = Field(description="True to close the incident")


@dataclass
class IncidentStore:
    """Stands in for a database."""

    incidents: dict[str, Incident] = field(default_factory=dict)

    def open(self, title: str, severity: Severity, runbook: str | None) -> Incident:
        incident = Incident(
            id=f"INC-{len(self.incidents) + 1}", title=title, severity=severity, runbook=runbook
        )
        self.incidents[incident.id] = incident
        return incident


def load_runbooks(folder: Path) -> dict[str, str]:
    """Every runbook's Markdown, keyed by slug (the file name without its extension)."""
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))}


def title_of(markdown: str) -> str:
    """The text of the first heading."""
    return markdown.splitlines()[0].lstrip("# ")


def build_server(runbooks: dict[str, str], store: IncidentStore) -> MCPServer:
    """Create the server. Taking its data as arguments is what makes it testable."""
    mcp = MCPServer(
        "oncall-desk",
        version="1.0.0",
        instructions="Search the runbooks before opening an incident, and link the one that fits.",
    )

    # Step 2: a read-only tool with structured output

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def search_runbooks(
        query: Annotated[str, Field(description="Words describing the symptom", min_length=1)],
        limit: Annotated[int, Field(description="Most results to return", ge=1, le=10)] = 3,
    ) -> SearchResults:
        """Find runbooks that match a symptom, best match first.

        Returns slugs. Read the full text from the resource runbook://{slug}.
        """
        words = set(re.findall(r"\w+", query.lower()))
        matches = []
        for slug, text in runbooks.items():
            score = len(words & set(re.findall(r"\w+", text.lower())))
            if score:
                matches.append(RunbookMatch(slug=slug, title=title_of(text), score=score))
        matches.sort(key=lambda m: (-m.score, m.slug))
        return SearchResults(matches=matches[:limit])

    # Step 3: a tool with a side effect, and errors the model can act on

    @mcp.tool()
    def open_incident(
        title: Annotated[str, Field(description="One line: what is broken", min_length=5)],
        severity: Annotated[
            Severity, Field(description="sev1: customers blocked. sev2: degraded. sev3: internal")
        ],
        runbook: Annotated[
            str | None, Field(description="Slug of the runbook being followed")
        ] = None,
    ) -> Incident:
        """Open an incident and page the on-call engineer. Returns the incident with its id."""
        if runbook is not None and runbook not in runbooks:
            raise ToolError(f"No runbook {runbook!r}. Available: {', '.join(runbooks)}")
        return store.open(title, severity, runbook)

    # Step 4: data the application can load

    @mcp.resource("runbook://index", mime_type="text/markdown")
    def runbook_index() -> str:
        """All runbooks, one per line."""
        return "\n".join(f"- {slug}: {title_of(text)}" for slug, text in runbooks.items())

    @mcp.resource("runbook://{slug}", mime_type="text/markdown")
    def runbook(slug: str) -> str:
        """The full text of one runbook."""
        if slug not in runbooks:
            raise ResourceNotFoundError(f"No runbook {slug!r}")
        return runbooks[slug]

    # Step 5: a workflow the user can start

    @mcp.prompt()
    def triage(symptom: str) -> str:
        """Work through a new problem step by step."""
        return (
            f"We are seeing this: {symptom}\n\n"
            "1. Search the runbooks for it.\n"
            "2. Tell me which runbook fits and why, or that none does.\n"
            "3. Propose a severity. Open an incident only after I agree."
        )

    # Step 6: ask the person before an action that matters

    def confirm_close(incident_id: str) -> Confirmation | Elicit[Confirmation]:
        """Decide whether closing needs a person's agreement. Runs before the tool body."""
        incident = store.incidents.get(incident_id)
        if incident and incident.severity == "sev1" and incident.status == "open":
            return Elicit(f"Close sev1 incident {incident.id}: {incident.title}?", Confirmation)
        return Confirmation(confirm=True)

    @mcp.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=True))
    def close_incident(
        incident_id: Annotated[str, Field(description="For example INC-1")],
        resolution: Annotated[str, Field(description="What fixed it", min_length=5)],
        answer: Annotated[Confirmation, Resolve(confirm_close)],
    ) -> Incident:
        """Close an incident. A person must confirm before a sev1 is closed."""
        incident = store.incidents.get(incident_id)
        if incident is None:
            known = ", ".join(store.incidents) or "none"
            raise ToolError(f"No incident {incident_id!r}. Known incidents: {known}")
        if not answer.confirm:
            raise ToolError(f"The user chose to keep {incident_id} open. Do not retry.")
        if incident.status == "open":
            incident.status = "closed"
            incident.resolution = resolution
        return incident

    return mcp


async def demo() -> None:
    async def ask_user(context, params) -> ElicitResult:
        print(f"  [server asks] {params.message}  -> yes")
        return ElicitResult(action="accept", content={"confirm": True})

    server = build_server(load_runbooks(RUNBOOKS), IncidentStore())
    async with Client(server, elicitation_callback=ask_user) as client:
        print("tools:", [t.name for t in (await client.list_tools()).tools])
        found = await client.call_tool("search_runbooks", {"query": "checkout database timeouts"})
        print("search:", found.structured_content)
        text = await client.read_resource("runbook://checkout-errors")
        print("read:", text.contents[0].text.splitlines()[0])
        incident = {"title": "Checkout is failing", "severity": "sev1", "runbook": "checkout"}
        print("mistake:", (await client.call_tool("open_incident", incident)).content[0].text)
        incident["runbook"] = "checkout-errors"
        opened = await client.call_tool("open_incident", incident)
        print("opened:", opened.structured_content["id"])
        closed = await client.call_tool(
            "close_incident", {"incident_id": "INC-1", "resolution": "Rolled back the deploy"}
        )
        print("closed:", closed.structured_content["status"])


def main() -> None:
    if "--serve" in sys.argv:
        # stdout belongs to the protocol from here on: never print() in a stdio server.
        build_server(load_runbooks(RUNBOOKS), IncidentStore()).run()
    else:
        asyncio.run(demo())


if __name__ == "__main__":
    main()
