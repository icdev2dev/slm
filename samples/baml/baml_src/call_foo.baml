enum  Sentiment {
    POSITIVE @description(#"
        anything that indicates positiveness
    "#)
    NEUTRAL
    NEGATIVE    
}

function GetSentiment(input_text:string) -> Sentiment  | null{
    client CustomGPT4oMini
    prompt #"
        describe in one word the sentiment of the sentence 
        --- Sentence ---
        {{input_text}} 
        ----------------
        {{ctx.output_format}}
    "#
}
