import asyncio
#from baml_client import b
from baml_client.async_client import b

from baml_py import BamlCtxManager
print(BamlCtxManager.mro()[1])


async def async_input(prompt: str) -> str:
    loop = asyncio.get_running_loop()
    # Run input() in a separate thread to avoid blocking the event loop
    return await loop.run_in_executor(None, input, prompt)

async def main():
    while True:
        user_response = await async_input("Please enter your input: ")
        print(f"You entered: {user_response}")
        result = await b.InContext(str=user_response)
        print(result)
        if result == True:
            result = await b.MainBifurcation(str=user_response)
            print(result)

if __name__ == "__main__":
    asyncio.run(main())

