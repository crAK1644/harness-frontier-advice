[Bug] Github Tool search_repository doesn't check repositories length

# Description
The `search_repositories` function in the Github Tool doesn't properly handle cases where the number of returned repositories is less than the requested `per_page` value. This leads to an `IndexError: list index out of range`.

## Screenshots or Logs (if applicable)
```
ERROR    list index out of range
         Traceback (most recent call last):
           File ".venv/lib/python3.13/site-packages/agno/tools/function.py", line 359, in execute
             self.result = self.function.entrypoint(**entrypoint_args, **self.arguments)
                           ~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
           File ".venv/lib/python3.13/site-packages/pydantic/_internal/_validate_call.py", line 38, in wrapper_function
             return wrapper(*args, **kwargs)
           File ".venv/lib/python3.13/site-packages/pydantic/_internal/_validate_call.py", line 111, in __call__
             res = self.__pydantic_validator__.validate_python(pydantic_core.ArgsKwargs(args, kwargs))
           File ".venv/lib/python3.13/site-packages/agno/tools/github.py", line 86, in search_repositories
             for repo in repositories[:per_page]:
                         ~~~~~~~~~~~~^^^^^^^^^^^
           File ".venv/lib/python3.13/site-packages/github/PaginatedList.py", line 110, in __iter__
             yield self.__list[index]
                   ~~~~~~~~~~~^^^^^^^
           File ".venv/lib/python3.13/site-packages/github/PaginatedList.py", line 77, in __getitem__
             return self.__elements[index]
                    ~~~~~~~~~~~~~~~^^^^^^^
         IndexError: list index out of range
```

## Environment
- OS: macOs
- Agno Version: v1.0.5
- External Dependency Versions: PyGithub 2.5.0
- Additional Environment Details: Python 3.13.1

## Possible Solutions (optional)
The `search_repositories` function should check the length of the `repositories` list before attempting to iterate up to `per_page`. 
