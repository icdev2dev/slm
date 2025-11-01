import yaml
import inspect
import os

from baml_py import ClientRegistry

from baml_client import sync_client
from baml_client import b

from baml_py import BamlCtxManager
print(BamlCtxManager.mro())




CR = ClientRegistry()
methods = inspect.getmembers(sync_client.BamlSyncClient, inspect.isfunction)

instance_methods = [(name, func) for name, func in methods if not ( isinstance(func, classmethod) or isinstance(func, staticmethod))]


method = getattr(b, instance_methods[0][0])

    
with open("clients.yaml", "r") as file:
    data = yaml.safe_load(file)

for client in data:

    provider = data[client]['provider']
    
    data[client]['options']['api_key'] = os.environ.get(data[client]['options']['api_key'])


    options = data[client]['options']

    CR.add_llm_client(client,provider=provider, options=options)
    

CR.set_primary ("Gpt40Mini")

if callable(method): 
    result = method("if x = 1 and y = 1 what is x+y?", { "client_registry": CR })
    assert(result.value == 4)
