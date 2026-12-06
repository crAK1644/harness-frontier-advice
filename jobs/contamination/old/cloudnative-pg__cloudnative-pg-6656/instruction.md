[Bug]: inconsistent default calculation for probes

### Is there an existing issue already for this bug?

- [x] I have searched for an existing issue, and could not find anything. I believe this is a new bug.

### I have read the troubleshooting guide

- [x] I have read the troubleshooting guide and I think this is a new bug.

### I am running a supported version of CloudNativePG

- [x] I have read the troubleshooting guide and I think this is a new bug.

### Contact Details

leonardo.cecchi@gmail.com

### Version

1.25 (latest patch)

### What version of Kubernetes are you using?

1.32

### What is your Kubernetes environment?

Self-managed: kind (evaluation)

### How did you install the operator?

YAML manifest

### What happened?

When developing #6623, we discovered that the new `.spec.probes` stanza introduces some possible inconsistencies in the calculation of the default values of the probes.

This is particularly relevant affecting startup and liveness probes due to existence of the `.spec.startDelay` and `.spec.livenessProbeTimeout` options.
When a custom probe is specified in the `.spec.probes` stanza, the corresponding timeout field in `.spec` (being `startDelay` or `livenessProbeTimeout`) is not considered, impacting the user experience.

We realized that there's a way to get the best of the two worlds by automatically calculating the failure threshold when left unspecified, based on the value of the above timeout fields.

### Cluster resource

```shell

```

### Relevant log output

```shell

```

### Code of Conduct

- [x] I agree to follow this project's Code of Conduct