@echo off
rem duettat-mcp - the MCP server (stdio; installed by duettat-setup)
"%~dp0..\python\python.exe" -m duetta_translator.mcp_server %*
