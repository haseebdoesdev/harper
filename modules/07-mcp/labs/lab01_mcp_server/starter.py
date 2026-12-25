"""An MCP server for an on-call desk: runbooks to read, incidents to open and close.

python starter.py           run a demo client against the server, in memory
python starter.py --serve   serve over stdio, for a real MCP host to launch

Do not add `from __future__ import annotations`: the SDK reads your annotations when a
tool is registered, and cannot resolve names that are local to `build_server`.
"""

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resolve import Elicit
from mcp.types import ElicitResult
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
    raise NotImplementedError("Step 1: read every *.md file in the folder, in name order")


def title_of(markdown: str) -> str:
    """The text of the first heading."""
    raise NotImplementedError("Step 1: '# Disk full' becomes 'Disk full'")


def build_server(runbooks: dict[str, str], store: IncidentStore) -> MCPServer:
    """Create the server. Taking its data as arguments is what makes it testable."""
    mcp = MCPServer(
        "oncall-desk",
        version="1.0.0",
        instructions="Search the runbooks before opening an incident, and link the one that fits.",
    )

    # Nothing below is registered yet. Each step: write the body, describe and constrain
    # the parameters with Annotated[..., Field(...)], then add the decorator.

    def search_runbooks(query: str, limit: int = 3) -> SearchResults:
        """Find runbooks that match a symptom, best match first.

        Returns slugs. Read the full text from the resource runbook://{slug}.
        """
        raise NotImplementedError("Step 2: a read-only tool")

    def open_incident(title: str, severity: Severity, runbook: str | None = None) -> Incident:
        """Open an incident and page the on-call engineer. Returns the incident with its id."""
        raise NotImplementedError("Step 3: a tool with a side effect")

    def runbook_index() -> str:
        """All runbooks, one per line."""
        raise NotImplementedError("Step 4: the resource runbook://index")

    def runbook(slug: str) -> str:
        """The full text of one runbook."""
        raise NotImplementedError("Step 4: the resource template runbook://{slug}")

    def triage(symptom: str) -> str:
        """Work through a new problem step by step."""
        raise NotImplementedError("Step 5: a prompt")

    def confirm_close(incident_id: str) -> Confirmation | Elicit[Confirmation]:
        """Decide whether closing needs a person's agreement. Runs before the tool body."""
        raise NotImplementedError("Step 6: ask only for an open sev1")

    def close_incident(incident_id: str, resolution: str, answer: Confirmation) -> Incident:
        """Close an incident. A person must confirm before a sev1 is closed."""
        raise NotImplementedError("Step 6: a tool that depends on confirm_close")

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
