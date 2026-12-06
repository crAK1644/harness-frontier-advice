[Discussion][TAS] Best effort placements for pods in lower tier of topology

<!-- Please only use this template for submitting enhancement requests -->

**What would you like to be added**:

We have a rough topology like this: node -> superNode -> RDMA domain -> Zone.

![image](https://github.com/user-attachments/assets/d9526ab6-99e2-4f9e-8bea-25f50fbcc284)

We want to build the topology like:
```
  levels:
  - nodeLabel: "cloud.provider.com/topology-zone"
  - nodeLabel: "cloud.provider.com/topology-rdma-domain"
  - nodeLabel: "cloud.provider.com/topology-supernode"
```

So if we want to deploy a job with 4 replicas, each requests 8 GPUs, we can simply set  the annotation like 
```
kueue.x-k8s.io/podset-required-topology: "cloud.provider.com/topology-supernode"
```

then we'll find a supernode.

However, if we want to deploy a 16 replica job, which means 4 superNodes, we have to set the job annotation like

```
kueue.x-k8s.io/podset-required-topology: "cloud.provider.com/topology-rdma-domain"
```

because obviously a supernode is not fit. Then comes the question, is there any way to make sure the 16 pods are colocated within 4 superNodes, rather than 16 pods in 8 superNodes which means fragmentation.

I haven't tried with TAS yet, just ask this question ahead. And what scheduling instructions will be injected?

Ticketed the issue here just in case others have similar questions.

**Why is this needed**:

**Completion requirements**:

This enhancement requires the following artifacts:

- [ ] Design doc
- [ ] API change
- [ ] Docs update

The artifacts should be linked in subsequent comments.
