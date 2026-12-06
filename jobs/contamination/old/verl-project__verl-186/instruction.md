'NVMegatronRayWorkerGroup' object has no attribute 'compute_log_prob' when running `run_deepseek_full_hh_rlhf.sh`

Full error:
```
Traceback (most recent call last):
  File "verl/verl/trainer/main_ppo.py", line 99, in main
    ray.get(main_task.remote(config))
  File "/root/miniconda3/lib/python3.10/site-packages/ray/_private/auto_init_hook.py", line 21, in auto_init_wrapper
    return fn(*args, **kwargs)
  File "/root/miniconda3/lib/python3.10/site-packages/ray/_private/client_mode_hook.py", line 103, in wrapper
    return func(*args, **kwargs)
  File "/root/miniconda3/lib/python3.10/site-packages/ray/_private/worker.py", line 2667, in get
    values, debugger_breakpoint = worker.get_objects(object_refs, timeout=timeout)
  File "/root/miniconda3/lib/python3.10/site-packages/ray/_private/worker.py", line 864, in get_objects
    raise value.as_instanceof_cause()
ray.exceptions.RayTaskError(AttributeError): ray::main_task() (pid=147796, ip=172.19.242.179)
  File "verl/verl/trainer/main_ppo.py", line 185, in main_task
    trainer.fit()
  File "verl/verl/trainer/ppo/ray_trainer.py", line 611, in fit
    old_log_prob = self.actor_rollout_wg.compute_log_prob(batch)
AttributeError: 'NVMegatronRayWorkerGroup' object has no attribute 'compute_log_prob'
```