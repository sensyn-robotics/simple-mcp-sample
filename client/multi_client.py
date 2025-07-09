import asyncio
import os
import google.generativeai as genai
from dotenv import load_dotenv
from single_client import MCPClient

load_dotenv()

class MultiMCPClient:
    def __init__(self):
        self.clients: dict[str, MCPClient] = {}
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable not set.")
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-1.5-flash')

    async def add_client(self, server_name: str, server_script_path: str):
        """
        Add a new MCP client connection.
        """
        client = MCPClient(server_name)
        await client.connect_to_server(server_script_path)
        self.clients[server_name] = client
    
    async def process_query(self, query: str) -> str:
        """
        Process query across all connected servers.
        """
        all_tools = []
        for client in self.clients.values():
            response = await client.session.list_tools()
            for tool in response.tools:
                # Clean the schema for Gemini compatibility
                cleaned_schema = dict(tool.inputSchema)
                if "additionalProperties" in cleaned_schema:
                    del cleaned_schema["additionalProperties"]
                
                tool_def = {
                    "function_declarations": [{
                        "name": f"{client.server_name}-{tool.name}",
                        "description": tool.description,
                        "parameters": cleaned_schema,
                    }]
                }
                all_tools.append(tool_def)

        chat = self.model.start_chat()
        response = chat.send_message(
            query,
            tools=all_tools,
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
                full_tool_name = tool_call.name
                server_name, tool_name = full_tool_name.split("-", 1)

                if server_name not in self.clients:
                    final_text.append(f"Error: Server '{server_name}' not found")
                    continue

                client = self.clients[server_name]
                tool_args = dict(tool_call.args)
                
                final_text.append(f"[{server_name}] Calling tool {tool_name} with args {tool_args}")
                result = await client.session.call_tool(tool_name, tool_args)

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
        Run intaractive caht loop.
        """
        print("\nMultiMCP client started!")
        print("\nType your queries or 'quit' to exit.")

        while True:
            try:
                query = input("\nQuery: ").strip()

                if query.lower() == "quit":
                    break

                response = await self.process_query(query)
                print(f"\n{response}")

            except Exception as e:
                print(f"\nError: {str(e)}")

    async def cleanup(self):
        """
        Clean up all client connections.
        """
        cleanup_errors = []
        for name, client in reversed(list(self.clients.items())):
            try:
                await client.cleanup()
            except Exception as e:
                cleanup_errors.append(f"Error cleaning up {name}: {e}")

        if cleanup_errors:
            print("Cleanup warnings:")
            for error in cleanup_errors:
                print(f"    - {error}")

async def main():
    import sys

    if len(sys.argv) < 3:
        print("Usage: python client.py <server1_name> <server1_script> [server2_name] [server2_script] ...")
        sys.exit(1)

    client = MultiMCPClient()
    try:
        # Add each server connection
        for i in range(1, len(sys.argv), 2):
            server_name = sys.argv[i]
            server_script = sys.argv[i + 1]
            await client.add_client(server_name, server_script)

        await client.chat_loop()
    finally:
        await client.cleanup()

if __name__ == "__main__":
    asyncio.run(main())