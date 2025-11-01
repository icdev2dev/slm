class IdentifiedRoot {
    k1 string @description(#"
        identified FULL root of menu in menu for given parapraph
    "#)
}

class Question {
    q1 string @description(#"
        question that, if answered, will enable the user to navigate to the next level of depth
    "#)
}




function MenuBranch(p1:string @description(#"
    given paragraph    
"#)) -> IdentifiedRoot {

    client CustomO3
    prompt #"

        {{ _.role('user') }}
        {{ p1}}

        {{ _.role('system') }}

        Essentially given a paragraph you will generate the identified FULL root of menu (xquery is fine) 
        starting with /menu.

        <menu>

            <orders>
                <help with existing orders>
                    <missing label to return part/>
                    <defective parts/>
                </help with existing orders>
                <create new orders/>
                <cancel an order/>
            </orders>
            <quotes>
                <help with quotes>
                        <how to add parts to quotes/>
                        <how to delete parts from quotes/>
                </help with quotes>
                <missing discount in quotes/>
            </quotes>

        </menu>

            {{ ctx.output_format }}
     

    "#
} 

function NextQuestions (p1:string @description(#"
    given paragraph
"#))  ->  (Question)[] {
    client CustomO3
    prompt #"

        {{ _.role('user') }}
        {{ p1}}

        {{ _.role('system') }}

        You are efficient conversation generator. 
        Essentially given a paragraph you will generate the 
        next set of  questions that will, if answered, will provide with an 
        efficient way of identifing the deeper leaf from the leaves. 
        Each question should be one liner. 
        If the identified FULL root is at a leaf node, generate an empty set of next questions.

        <menu>

            <orders>
                <help with existing orders>
                    <missing label to return part/>
                    <defective parts/>
                </help with existing orders>
                <create new orders/>
                <cancel an order/>
            </orders>
            <quotes>
                <help with quotes>
                        <how to add parts to quotes/>
                        <how to delete parts from quotes/>
                </help with quotes>
                <missing discount in quotes/>
            </quotes>

        </menu>
    {{ ctx.output_format }}
     

    "#
}
