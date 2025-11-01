from baml_client import b
from brengine import GenericPolicyEngine

regions = []

rules = ["If it is ListAgents, there should be 0 agents ", 
         "If it is SpecificAgent, there should be  1 agent",
         "If it is MultiAgent, there should be MORE THAN 1 agent.", 
         "If Compact and MultiAgent, then there should be more than one agent and OneShot."
        ]



facts = {
    # Region facts
    "RegionRegionType": "MultiAgent",
    "RegionMode": "Chat",
    "RegionLayout": "Compact",
    "RegionModality": "OneShot",
    "RegionRequestedOutput": "Text",
    "RegionAgentCount": 2,
    "RegionPresentationHints": ["PreferTimeline"],
    "RegionRequestedToolIds": ["weather.getCurrent"],
    # Context facts
    "ContextDeviceType": "desktop",
    "ContextMicAvailable": False,
    "ContextCameraAvailable": True,
    "ContextRole": "user",
    "ContextFeatureTimelineEnabled": True,
    "ContextPolicyExternalToolsAllowed": True,
    "ContextPolicyGeo": "US",
    "ContextThemeVibeOverride": "NightDark",
    "ContextOAuthConnected": {"weather": False},
    # Agent facts (aggregated)
    "AgentCanChat": True,
    "AgentCanAudioIn": True,
    "AgentHasHistoryEvents": False,
    "AgentSupportedOutputFormats": ["Text", "JSON"],
    "AgentSupportedModalities": ["Chat", "Audio"],
}


compiled_rules = b.CompileGenericPolicy(rules=rules)

res = GenericPolicyEngine(compiled_rules).evaluate(facts)
print(res)



