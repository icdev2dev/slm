from baml_client import b

from baml_client.type_builder import TypeBuilder


tb= TypeBuilder()
a = tb.VarName.add_value("PPA-3")
a.alias("Amount")


print(b.ExtractPolicyNorm(
    "Director Level approval is required unless two managers have approved when expense is above 1000 USD and less than 5000 USD.", 
    baml_options={"tb": tb}
))


