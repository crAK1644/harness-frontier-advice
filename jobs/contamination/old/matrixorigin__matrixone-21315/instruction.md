[Bug]: MO hung when reconnecting logtail frequently

### Is there an existing issue for the same bug?

- [x] I have checked the existing issues.

### Branch Name

main

### Commit ID

1861dc6f7

### Other Environment Information

```Markdown
- Hardware parameters:
- OS type:
- Others:
```

### Actual Behavior

```
The last packet successfully received from the server was 60,059 milliseconds ago.  The last packet sent successfully to the server was 60,059 milliseconds ago.
The new connection[346] has been established, and the old connection[311] has been closed.
2025-05-07 16:20:12 INFO  jTPCCTerminal:376 - Terminal 'Term-04' has re-connected to server, this terminal will continue....
2025-05-07 16:20:12 ERROR jTPCCConnection:327 - The connection[327] has not been valid.
2025-05-07 16:20:12 FATAL jTPCCTerminal:214 - [UNEXPECTED][TT_NEW_ORDER][CONNECTION] The connection[327] has not been valid, caused by: Communications link failure

The last packet successfully received from the server was 60,057 milliseconds ago.  The last packet sent successfully to the server was 60,057 milliseconds ago.
The new connection[347] has been established, and the old connection[327] has been closed.
2025-05-07 16:20:12 INFO  jTPCCTerminal:376 - Terminal 'Term-20' has re-connected to server, this terminal will continue....
2025-05-07 16:20:13 ERROR jTPCCConnection:327 - The connection[318] has not been valid.
2025-05-07 16:20:13 FATAL jTPCCTerminal:214 - [UNEXPECTED][TT_NEW_ORDER][CONNECTION] The connection[318] has not been valid, caused by: Communications link failure

The last packet successfully received from the server was 60,059 milliseconds ago.  The last packet sent successfully to the server was 60,059 milliseconds ago.
The new connection[348] has been established, and the old connection[318] has been closed.
2025-05-07 16:20:13 ERROR jTPCCConnection:327 - The connection[317] has not been valid.
```

### Expected Behavior

_No response_

### Steps to Reproduce

```Markdown
modify codes:

func CNRecvErrInjected() (bool, int) {
	return true, 30
	//p, _, injected := fault.TriggerFault(FJ_CNRecvErr)
	//return injected, int(p)
}


TN config:

[tn.Ckp]
flush-interval = "2s"
min-count = 3
scan-interval = "2s"
incremental-interval = "5s"
global-min-count = 4



and then run Tpcc-10
```

### Additional information

_No response_