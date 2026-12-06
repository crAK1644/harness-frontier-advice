Enable new repo return 'Internal Server Error'

### Component

server

### Describe the bug

**Issue**

When enabling a repository, PostRepo calls OrgFindByName to verify the organization. If the organization does not exist, it should return a types.RecordNotExist error ([reference](https://github.com/woodpecker-ci/woodpecker/blob/main/server/api/repo.go#L130)).

After [this commit](https://github.com/woodpecker-ci/woodpecker/pull/4687), OrgFindByName no longer returns this error, causing unexpected failures.

**Impact**

This breaks error handling in PostRepo, leading to failed repository enablement for non-existent organizations.

Links

Code Reference: https://github.com/woodpecker-ci/woodpecker/blob/main/server/api/repo.go#L130

Commit: https://github.com/woodpecker-ci/woodpecker/pull/4687
 
 error:
 ```2025/01/12 19:02:54 [Recovery] 2025/01/12 - 19:02:54 panic recovered:
POST /api/repos?forge_remote_id=1 HTTP/1.1
Host: localhost:8000
Accept: */*
Accept-Encoding: gzip, deflate, br, zstd
Accept-Language: en-US,en;q=0.9
Connection: keep-alive
Content-Length: 0
Cookie: _atl_bitbucket_remember_me=
user_sess=
Origin: http://localhost:8000
Referer: http://localhost:8000/repos/add
Sec-Ch-Ua: "Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"
Sec-Ch-Ua-Mobile: ?0
Sec-Ch-Ua-Platform: "Linux"
Sec-Fetch-Dest: empty
Sec-Fetch-Mode: cors
Sec-Fetch-Site: same-origin
User-Agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36


runtime error: invalid memory address or nil pointer dereference
/home/tal/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.23.4.linux-amd64/src/runtime/panic.go:262 (0x442c3d)
	panicmem: panic(memoryError)
/home/tal/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.23.4.linux-amd64/src/runtime/signal_unix.go:917 (0x482384)
	sigpanic: panicmem()
/home/tal/woodpecker-github/woodpecker/server/api/repo.go:149 (0x13d6b7d)
	PostRepo: repo.OrgID = org.ID
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/session/user.go:118 (0x13b8fb2)
	MustUser.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/token/token.go:40 (0x14690ab)
	Refresh: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/session/user.go:73 (0x13b9587)
	SetUser.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/store.go:28 (0x14731d8)
	Store.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/logger.go:37 (0x14729c8)
	Logger.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/header/header.go:38 (0x1468d0c)
	Options: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/middleware/header/header.go:30 (0x1468ba4)
	NoCache: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/woodpecker-github/woodpecker/server/router/router.go:44 (0x1472836)
	Load.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/recovery.go:102 (0xfde0bc)
	CustomRecoveryWithWriter.func1: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/context.go:185 (0xfcb819)
	(*Context).Next: c.handlers[c.index](c)
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/gin.go:633 (0xfdbb49)
	(*Engine).handleHTTPRequest: c.Next()
/home/tal/go/pkg/mod/github.com/gin-gonic/gin@v1.10.0/gin.go:589 (0xfdb61b)
	(*Engine).ServeHTTP: engine.handleHTTPRequest(c)
/home/tal/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.23.4.linux-amd64/src/net/http/server.go:3210 (0xc369d6)
	serverHandler.ServeHTTP: handler.ServeHTTP(rw, req)
/home/tal/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.23.4.linux-amd64/src/net/http/server.go:2092 (0xc03674)
	(*conn).serve: serverHandler{c.server}.ServeHTTP(w, w.req)
/home/tal/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.23.4.linux-amd64/src/runtime/asm_amd64.s:1700 (0x488500)
	goexit: BYTE	$0x90	// NOP```

### Steps to reproduce

1. start with new woodpecker with no orgs and repos
2. enable repo

### Expected behavior

_No response_

### System Info

```shell
branch main
```


### Additional context

_No response_

### Validations

- [X] Read the [docs](https://woodpecker-ci.org/docs/intro).
- [X] Check that there isn't [already an issue](https://github.com/woodpecker-ci/woodpecker/issues) that reports the same bug to avoid creating a duplicate.
- [X] Checked that the bug isn't fixed in the `next` version already [https://woodpecker-ci.org/faq#which-version-of-woodpecker-should-i-use]