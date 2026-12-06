[Bug]: Configuration logic in the instance manager uses heuristic instead of on-disk version

### Is there an existing issue already for this bug?

- [x] I have searched for an existing issue, and could not find anything. I believe this is a new bug.

### I have read the troubleshooting guide

- [x] I have read the troubleshooting guide and I think this is a new bug.

### I am running a supported version of CloudNativePG

- [x] I have read the troubleshooting guide and I think this is a new bug.

### Contact Details

marco.nenciarini@enterprisedb.com

### Version

trunk (main)

### What version of Kubernetes are you using?

1.32

### What is your Kubernetes environment?

Self-managed: kind (evaluation)

### How did you install the operator?

YAML manifest

### What happened?

The configuration generator in the instance manager attempts to guess the PostgreSQL version using a heuristic based on the image name that is present in the status. This is inaccurate, as the instance manager has first-hand access to the data directory.

The instance manager should inspect the data directory on disk to determine the PostgreSQL major version, ensuring accurate configuration generation regardless of the cluster status's content.

### Code of Conduct

- [x] I agree to follow this project's Code of Conduct