from baml_client import b




while True:
    input_string = input(" Input some string")
    ret_val = b.MenuBranch(input_string)

    print(ret_val.k1)

    questions = b.NextQuestions(input_string)
    for question in questions:

        print( question.q1)

