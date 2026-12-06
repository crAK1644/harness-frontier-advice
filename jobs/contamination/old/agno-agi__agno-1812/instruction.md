[MistralAI][Tool Call]Failed to convert response to pydantic model

Hi,

I've created an Agent that works pretty well in general
```    
return Agent(
        model=MistralChat(id="mistral-large-latest", response_format={
              "type": "json_object",
          }),
        tools=[GoogleSearch(fixed_language="en")],
        description=description_en,
        instructions=instructions_en,
        guidelines=guidelines_en,
        structured_outputs=False,
        parse_response=True,
        response_model=CustomResponse,
        markdown=True,
        show_tool_calls=False,
        debug_mode=debug,
        monitoring=True,
    )
```

but sometimes, I don't know why, the behavior is not correct and I get an error. Below, It's like it tries to convert the Functions inside the DEBUG to a json.

```
DEBUG    Functions: {'google_search': Function(name='google_search', description='Use this function to search Google for a specified query.\n\nArgs:\n    query (str): The query to search     
         for.\n    max_results (int, optional): The maximum number of results to return. Default is 5.\n    language (str, optional): The language of the search results. Default is           
         "en".\n\nReturns:\n    str: A JSON formatted string containing the search results.', parameters={'type': 'object', 'properties': {'query': {'type': 'string'}, 'max_results': {'type':
         'number'}, 'language': {'type': 'string'}}, 'required': ['query']}, strict=None, entrypoint=<function GoogleSearch.google_search at 0x10b2b91c0>, sanitize_arguments=True,            
         show_result=False, stop_after_tool_call=False, pre_hook=None, post_hook=None)}                                                                                                        
DEBUG    ---------- Mistral Response End ----------                                                                                                                                            
DEBUG    Added 4 Messages to AgentMemory                                                                                                                                                       
DEBUG    Added AgentRun to AgentMemory                                                                                                                                                         
DEBUG    --**-- Logging Agent Run                                                                                                                                                              
DEBUG    *********** Agent Run End: 66f58dd1-6c2a-4eeb-b6b8-0dcd283eaefc ***********                                                                                                           
WARNING  Failed to convert response to pydantic model: 1 validation error for CustomResponse                                                                                                     
           Input should be an object [type=model_type, input_value=[{'name': 'google_search'...sins APPLE'}}], input_type=list]                                                      
             For further information visit https://errors.pydantic.dev/2.10/v/model_type                                                                                                       
WARNING  Failed to convert response to response_model                                                                                                                                          
Error analyzing brand: 'str' object has no attribute 'model_dump'

```

Or sometimes, I can see on debug mode that I have a correct json rendered but still at the end I get.
```
WARNING  Failed to convert response to pydantic model: 1 validation error for ShopResponse                                                                                                     
         observations                                                                                                                                                                          
           Input should be a valid array [type=list_type, input_value=None, input_type=NoneType]                                                                                               
             For further information visit https://errors.pydantic.dev/2.10/v/list_type                                                                                                        
WARNING  Failed to convert response to response_model                                                                                                                                          
Error analyzing brand: 'str' object has no attribute 'model_dump'
```

After few retry, it works and no problems.

It's pretty random and I don't know what I should do. If it's something to do with the model or not.


