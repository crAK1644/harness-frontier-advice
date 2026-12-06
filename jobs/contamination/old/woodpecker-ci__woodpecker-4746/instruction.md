Race condition while rendering pipeline commit

### Component

web-ui

### Describe the bug

https://github.com/user-attachments/assets/ae56c58f-717b-4915-aad3-effdd9640fe2

Sometimes `pipeline.` is rendered instead of the commit hash. I guess that's a race condition during data loading from pinia. What I'm wondering about it, this only happens while a user is logged in. If the pipeline list is loaded as unauthenticated, everything seems to be working as intended.

### Steps to reproduce

Reload the pipeline list multiple times.

### Expected behavior

_No response_

### System Info

```shell
{"source":"https://github.com/woodpecker-ci/woodpecker","version":"next-d0e4a176f1"}
```


### Additional context

_No response_

### Validations

- [X] Read the [docs](https://woodpecker-ci.org/docs/intro).
- [X] Check that there isn't [already an issue](https://github.com/woodpecker-ci/woodpecker/issues) that reports the same bug to avoid creating a duplicate.
- [X] Checked that the bug isn't fixed in the `next` version already [https://woodpecker-ci.org/faq#which-version-of-woodpecker-should-i-use]