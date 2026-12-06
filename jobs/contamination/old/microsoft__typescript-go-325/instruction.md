Crash on `tsc` subcommand when building with `go build`

```
PS D:\typescript-go> .\built\local\tsgo.exe tsc ./blah.ts
```

```
panic: vfs: path "bundled:///libs/lib.d.ts" is not absolute

goroutine 8 [running]:
github.com/microsoft/typescript-go/internal/vfs.rootLength({0x4000012f48, 0x18})
        D:/typescript-go/internal/vfs/vfs.go:74 +0x88
github.com/microsoft/typescript-go/internal/vfs.splitPath({0x4000012cc0?, 0xd?})
        D:/typescript-go/internal/vfs/vfs.go:81 +0x2c
github.com/microsoft/typescript-go/internal/vfs.(*common).rootAndPath(0x7ff6b5ccb618, {0x4000012cc0?, 0x7300000001?})
        D:/typescript-go/internal/vfs/vfs.go:88 +0x2c
github.com/microsoft/typescript-go/internal/vfs.(*common).ReadFile(0x18?, {0x4000012cc0?, 0x0?})
        D:/typescript-go/internal/vfs/vfs.go:157 +0x20
github.com/microsoft/typescript-go/internal/vfs.(*osFS).ReadFile(0x7ff6b5ccb618, {0x4000012cc0, 0x18})
        D:/typescript-go/internal/vfs/os.go:77 +0x70
github.com/microsoft/typescript-go/internal/compiler.(*compilerHost).GetSourceFile(0x4000012cc0?, {0x4000012cc0, 0x18}, 0x1)
        D:/typescript-go/internal/compiler/host.go:65 +0x34
github.com/microsoft/typescript-go/internal/compiler.(*fileLoader).parseSourceFile(0x4000000d80, {0x4000012cc0, 0x18})
        D:/typescript-go/internal/compiler/fileloader.go:218 +0xc4
github.com/microsoft/typescript-go/internal/compiler.(*fileLoader).startTasks.(*parseTask).start.func1()
        D:/typescript-go/internal/compiler/fileloader.go:178 +0x38
github.com/microsoft/typescript-go/internal/core.(*WorkGroup).Run.func1()
        D:/typescript-go/internal/core/workgroup.go:25 +0xf4
created by github.com/microsoft/typescript-go/internal/core.(*WorkGroup).Run in goroutine 1
        D:/typescript-go/internal/core/workgroup.go:19 +0x7c
```