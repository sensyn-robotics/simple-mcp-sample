import asyncio
import os
from typing import Optional
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()


class MCPClient:
    def __init__(self, server_name: str):
        """
        Initialize session and client objects.
        """
        self.server_name = server_name
        self.session: Optional[ClientSession] = None
        self.exit_stack = AsyncExitStack()
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable not set.")
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')
        self.tools: list[dict] = []

    async def connect_to_server(self, server_script_path: str):
        """
        Connect to an MCP server

        Args:
            server_script_path: Path to the server script (.py or .js)
        """

        print("Connecting to the MCP server...")

        is_python = server_script_path.endswith(".py")
        is_js = server_script_path.endswith(".js")
        if not (is_python or is_js):
            raise ValueError("Server script must be a .py or a .js file.")
        
        command = "python" if is_python else "node"
        print(f"Command is {command}")

        server_params = StdioServerParameters(
            command=command,
            args=[server_script_path],
            env=None
        )

        stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.stdio, self.write = stdio_transport
        self.session = await self.exit_stack.enter_async_context(ClientSession(self.stdio, self.write))

        print(f"Connected to the server '{self.server_name}'!")
        print("Waiting for server to initialize...")

        await self.session.initialize()

        print("Server initialized!")

        # List available tools
        response = await self.session.list_tools()
        tools = response.tools
        print("\nConnected to the server with tools: ", [tool.name for tool in tools])

    async def process_query(self, query: str) -> str:
        """
        Process a query using Gemini and available tools
        """
        list_tools_response = await self.session.list_tools()
        
        # Convert MCP tools to Gemini function declarations
        available_tools = []
        for tool in list_tools_response.tools:
            # Clean the schema for Gemini compatibility
            cleaned_schema = dict(tool.inputSchema)
            if "additionalProperties" in cleaned_schema:
                del cleaned_schema["additionalProperties"]
                
            tool_def = {
                "function_declarations": [{
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": cleaned_schema,
                }]
            }
            available_tools.append(tool_def)

        chat = self.model.start_chat()

        response = chat.send_message(
            query,
            tools=available_tools,
        )

        final_text = []

        # Check if Gemini wants to use tools
        function_calls = []
        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if part.function_call:
                    function_calls.append(part.function_call)

        if function_calls:
            # Execute tool calls
            for tool_call in function_calls:
                tool_name = tool_call.name
                tool_args = dict(tool_call.args)

                final_text.append(f"[Calling tool {tool_name} with args {tool_args}]")
                
                result = await self.session.call_tool(tool_name, tool_args)

                # Extract text content from MCP result
                if hasattr(result, 'content') and result.content:
                    if isinstance(result.content, list) and len(result.content) > 0:
                        text_content = result.content[0]
                        if hasattr(text_content, 'text'):
                            response_text = text_content.text
                        else:
                            response_text = str(text_content)
                    else:
                        response_text = str(result.content)
                else:
                    response_text = str(result)
                
                final_text.append(f"Tool result: {response_text}")
        else:
            # No tools called, just return the text response
            if response.text:
                final_text.append(response.text)

        return "\n".join(final_text)

    async def chat_loop(self):
        """
        Run an interactive chat loop
        """
        print("\nMCP client started!")
        print("\nType your queries or 'quit' to exit.")

        while True:
            try:
                query = input("\nQuery: ").strip()
                if query.lower() == "quit":
                    break

                response = await self.process_query(query)
                print("\n" + response)

            except Exception as e:
                print(f"\nChat Error: {str(e)}")

    async def cleanup(self):
        """
        Clean up resources
        """
        await self.exit_stack.aclose()

async def main():
    import sys

    if len(sys.argv) < 3:
        print("Usage: python single-client.py <server_name> <server_script_path>")
        sys.exit(1)

    try:
        server_name = sys.argv[1]
        server_script_path = sys.argv[2]

        client = MCPClient(server_name)
        await client.connect_to_server(server_script_path)
        await client.chat_loop()

    finally:
        await client.cleanup()

if __name__ == "__main__":
    asyncio.run(main())