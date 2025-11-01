
from baml_client import b
from baml_py import Collector, ClientRegistry
import os

cr = ClientRegistry()
collector = Collector(name="test")


clients = {
    "CustomO3Mini": "o3-mini",
    "CustomGpt4o": "gpt-4o",
    "CustomGpt4oMini": "gpt-4o-mini"
}

num_iter = 3
for name, model in clients.items():

    cr.add_llm_client(name=name, provider='openai', options={
        "model": model,
        "api_key": os.environ.get("OPENAI_API_KEY")
    })


# Set it as primary
cr.set_primary('MyClient')

while True:
    input_text = input("type a sentence: ")
#    collector.clear()
    acc_results = []


    for _ in range(num_iter):

        for name, _ in clients.items():
            
            cr.set_primary(name)

            result = b.GetSentiment(input_text=input_text, baml_options={"collector": collector, "client_registry": cr})
            acc_results.append(result)

#        print(collector.logs[-1].id, collector.logs[-1].calls[0].provider, collector.logs[-1].calls[0].client_name)
#        print( collector.logs[-1].calls[0].timing)
#        import json
#        print( collector.logs[-1].calls[0].http_request.body.json())
#        print( collector.logs[-1].calls[0].http_response.body.json())
#        print(collector.last.usage)
    start = 0

    for log in collector.logs:
        print(log.calls[0].client_name, acc_results[start], log.calls[0].timing)
        start = start+1
