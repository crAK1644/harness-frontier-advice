Extend GenericJob.GetPodSets() to allow error to be returned

<!-- Please only use this template for submitting clean up requests -->

**What would you like to be cleaned**:

Add an error to the return value of GetPodSets

**Why is this needed**:

As discussed in #3953 (https://github.com/kubernetes-sigs/kueue/pull/3953#discussion_r1913150063), extending the API would allow better error reporting in the AppWrapper integration. 