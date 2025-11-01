class Requirement {
    id int
    r1 string @description(#"
        job requirement
    "#)
}

class Nuance {
    c1 string @description(#"
        company context
    "#)
    k1 string[] @description(#"
        kpi success criteria
    "#)
    n1 string[] @description(#"
        nuanced expectations
    "#)
    r1 string[] @description(#"
        relevant company initiatives
    "#)
    p1 string[] @description(#"
        pain points
    "#)
    m1 string[] @description(#"
        market regulatory nuances
    "#)
    u1 string[] @description(#"
        user personas or targets
    "#)
    p2 string[] @description(#"
        provenance notes
    "#)
}
class NuancedRequirement {
    id int
    r1 string @description(#"
        job requirement
    "#)
    nuances Nuance[] @description(#"
        nuances of the job requirements
    "#)
}

function ContextSpecificRequirement (nuanced_requirement: NuancedRequirement, generic_requirement: Requirement) -> string {
    client CustomGPT4oMini
    prompt #"
        You are an expert at expanding the generic job requirement into a context specific job requirement in one paragraph through the use 
        of nuances acquired as a result of doing deep researh on the company.

        {{ctx.output_format}}

        {{_.role("user")}}

        # Generic Job Requirement: 
        {{generic_requirement.r1}}

        # Nuances of Job Requirement:
        ## Company Context
        {{nuanced_requirement.nuances[0].c1}}
        ## Kpi success criteria
        {{nuanced_requirement.nuances[0].k1}}
        ## Nuanced Expectations
        {{nuanced_requirement.nuances[0].n1}}

        ## Relevant company initiatives

        {{nuanced_requirement.nuances[0].r1}}
        ## Pain Points
        {{nuanced_requirement.nuances[0].p1}}
        ## Market regulatory nuances
        {{nuanced_requirement.nuances[0].m1}}
        ## User personas or targets
        {{nuanced_requirement.nuances[0].u1}}


    "#
}
function EnhanceRequirement (enhanced_research: string, specific_req: Requirement, requirements: Requirement[]) -> NuancedRequirement {
    client CustomGPT4oMini
    prompt #"
        You are an expert at 
        figuring out the nuances of the specific requirement through the enhanced research. Obviously there 
        might be more than one nuance for the job requirement. You also have access to ALL the job requirements. 
        Your job is to focus in on that one specific requirement distinguishing it from other job requirements.
        
        copy the id and requirement from specific requirement.

        {{ctx.output_format}}

        {{_.role("user")}}

        # Specific Requirement 
        ## id {{specific_req.id}}
        ## requirement {{specific_req}}
        
        # ALL Requirements

            {% for r in requirements %}
            
            - {{ r.r1 }}
            {% endfor %}


        # Enhanced Research 
        {{enhanced_research}}



    "#
}

function ExtractRequirements (jd: string) -> Requirement[] {
    client CustomGPT4oMini
    prompt #"
        You are an expert at extract job requirements out of a job description that is pertinent for 
        a experienced product manager. These requirements are expected to be further augmented by 
        additional deep research so as to make these requirements even more contextual. Additional augmentation 
        is NOT a part of your task.

        For each requirement:
            - generate a unique id
            - extract the requirment
        {{ctx.output_format}}

        Job Description: 
        {{_.role("user")}} {{ jd }}
    "#
}

