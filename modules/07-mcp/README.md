# Module 07: Model Context Protocol (MCP)

MCP is the common way to connect agents to tools and data that live in another program. In this module you build a server, build a host that uses several servers safely, and then write the protocol itself without an SDK, so that nothing about it is a mystery.

## What you will be able to do

- Explain what hosts, clients and servers each decide, and tell when MCP is the wrong choice
- Read MCP traffic over stdio and HTTP, and use it to find out why a connection fails
- Build a server with tools, resources, prompts, useful errors and questions to the user
- Build a host that combines servers without name clashes, asks before risky calls, and notices changed tools
- Protect a remote server with OAuth tokens, and recognize the attacks that target MCP setups
- Move between version 1 (`FastMCP`) and version 2 (`MCPServer`) of the Python SDK

## Before you start

You need [module 03](../03-tools-and-agent-loop/README.md): tool design and the agent loop. Basic `async`/`await` in Python helps, since the MCP SDK is asynchronous.

Everything runs offline. An API key makes labs 1 and 2 more interesting, and is not required.

**Time:** about 12 hours, of which 7 to 8 are labs.

**Versions:** protocol revision 2026-07-28 and version 2.4 of the `mcp` Python package, as of December 2026. Lessons 2 and 3 list what was different before, because you will meet both.

## Lessons

| # | Lesson | Question it answers |
| --- | --- | --- |
| 1 | [Why MCP, and how the pieces fit](lessons/01-why-mcp.md) | What problem does it solve, and who controls what? |
| 2 | [The protocol on the wire](lessons/02-the-protocol-on-the-wire.md) | What messages are actually sent? |
| 3 | [Building servers](lessons/03-building-servers.md) | How do I offer tools that any agent can use well? |
| 4 | [Clients and hosts](lessons/04-clients-and-hosts.md) | How does my agent use other people's servers safely? |
| 5 | [Remote servers, auth and security](lessons/05-remote-servers-auth-and-security.md) | What changes when a server is on the internet? |

## Labs

| Lab | You build | Do it after | Time |
| --- | --- | --- | --- |
| [Lab 1: An MCP server](labs/lab01_mcp_server/README.md) | An on-call desk with runbooks and incidents | Lesson 3 | 2 h |
| [Lab 2: An MCP agent](labs/lab02_mcp_agent/README.md) | A host with several servers, approval and pinning | Lesson 4 | 3 h |
| [Lab 3: The wire protocol](labs/lab03_wire_protocol/README.md) | A server and a client without the SDK | Lesson 5, or straight after lesson 2 | 3 h |

Then take the [quiz](quiz.md).

Next module: [Agent frameworks](../08-agent-frameworks/README.md).
