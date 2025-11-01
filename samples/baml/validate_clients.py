import yaml
import os

from baml_py import ClientRegistry


def main(client_yaml) :
    (client_registry, clients) = get_client_registry(client_yaml)
    print("Clients in client registry")
    for x in clients:
        print(x)


def get_client_registry(client_yaml):
    CR = ClientRegistry()
    clients = set()

    with open(client_yaml, "r") as file:
        data = yaml.safe_load(file)

    for client in data:

        provider = data[client]['provider']    
        api_key = os.environ.get(data[client]['options']['api_key'])

        if api_key:
#            print(f"adding {client}")
            data[client]['options']['api_key'] = os.environ.get(data[client]['options']['api_key'])
            options = data[client]['options']
            
            CR.add_llm_client(client,provider=provider, options=options)
            clients.add(client)
        else: 
            print(f"omiting  {client} because {data[client]['options']['api_key']} not detected in environment ")

    return (CR, clients)


if __name__ == "__main__": 
    main("clients.yaml")