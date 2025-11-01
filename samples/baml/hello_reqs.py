
from baml_client import b
from baml_client.types import Requirement

def list_to_str(s1) :
   re2 = ""
   for s in s1:
       re2 = re2+s
   return re2
   

def get_cached_requirements():
    requirements  = [] 
    with open("./data/affirm/cached_reqs.txt", "r") as CR:
        cached_requirements = CR.readlines()
        for cached_req in cached_requirements:
            scached_req = cached_req.split(",")
            req = Requirement(id=int(scached_req[0]), r1=scached_req[1])
            requirements.append(req)
    return requirements

def get_enhanced_research () -> str :
    with open("./data/affirm/en_r.txt", "r") as JD:
        text  = JD.readlines()

    text = ''.join(line.strip() for line in text)
    return text

def get_jd() -> str:
    with open("./data/affirm/jd.txt", "r") as JD:
        text  = JD.readlines()

    text = ''.join(line.strip() for line in text)
    return text


def requirement_nuances () : 
    en_r = get_enhanced_research()
    requirements = get_cached_requirements()

    map_g_to_e = {

    }

    for req in requirements:    
        enhanced_req = b.EnhanceRequirement(en_r, req, requirements)

        map_g_to_e[req.id]  = [req.r1, enhanced_req]


    for key in map_g_to_e:
        print("Original Requirement -> ")
        print("    " + map_g_to_e[key][0])

        print("     Nuances")
        print("           Company Context")
        print("                   " + map_g_to_e[key][1].nuances[0].c1)

        print("           Kpi success criteria")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].k1))

        print("           Nuanced Expectations")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].n1))

        print("           Relevant company initiatives")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].r1))

        print("           Pain Points")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].p1))

        print("           Market regulatory nuances")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].m1))

        print("           User Personas")
        print("                   " + list_to_str(map_g_to_e[key][1].nuances[0].u1))


        print("")






def get_requirements () :
    jd = get_jd()
    en_r = get_enhanced_research()

    requirements = b.ExtractRequirements(jd)

    map_g_to_e = {

    }


    for req in requirements:    

        enhanced_req = b.EnhanceRequirement(en_r, req, requirements)

        modified_req = b.ContextSpecificRequirement(enhanced_req, req)

        map_g_to_e[req.id]  = [req.r1, modified_req]

    for key in map_g_to_e:
        print("Original Requirement -> ")
        print("    " + map_g_to_e[key][0])

        print("     Enhanced Requirement")
        print("          " + map_g_to_e[key][1])
       

#get_cached_requirements()

# get_requirements()
#print (get_enhanced_research())

requirement_nuances()
