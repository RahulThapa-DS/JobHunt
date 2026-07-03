import asyncio
import os
from google.adk import Runner
from app.agent import workflow

async def main():
    print("Initializing ADK Runner for jobhunt workflow...")
    # pyrefly: ignore [unexpected-positional-argument]
    runner = Runner(workflow)
    
    # We simulate the user input
    user_query = "Look up company info and salary ranges for a Senior Software Engineer at Google."
    print(f"Running workflow with input: '{user_query}'")
    
    try:
        # pyrefly: ignore [unexpected-keyword]
        async for event in runner.run(user_content=user_query):
            print(f"--> Emitted Event: {event}")
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # Ensure environment variables are loaded
    from dotenv import load_dotenv
    load_dotenv()
    asyncio.run(main())
