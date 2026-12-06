[Feature]: Add support for `client-gen`

### Is there an existing issue already for this feature request/idea?

- [x] I have searched for an existing issue, and could not find anything. I believe this is a new feature request to be evaluated.

### What problem is this feature going to solve? Why should it be added?

Due to a single missing field (`SchemeGroupVersion`), the `api/v1` API is not compatible with the k8s [`client-gen`](https://github.com/kubernetes/community/blob/master/contributors/devel/sig-api-machinery/generating-clientset.md) tool for generating golang CRD clients. [The project already has this field](https://github.com/cloudnative-pg/cloudnative-pg/blob/main/api/v1/groupversion_info.go#L55), but it uses the wrong name.

### Describe the solution you'd like

Add a `SchemeGroupVersion = GroupVersion` field to the `groupversion` file for compatibility with `client-gen`.

### Describe alternatives you've considered

Patch the files locally every time they're generated in every project:
`find $PATH_TO_GENERATED_CLIENT -type f -name '*.go' -exec sed 's/SchemeGroupVersion/GroupVersion/' {} \;`

### Additional context

_No response_

### Backport?

Yes

### Are you willing to actively contribute to this feature?

Yes

### Code of Conduct

- [x] I agree to follow this project's Code of Conduct