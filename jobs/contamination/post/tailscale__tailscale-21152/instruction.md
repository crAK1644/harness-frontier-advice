net/netmon, net/dns: no working path for a standalone binary on Android (Termux)

Running a `tailscale.com`-based CLI as a plain `android/arm64` binary under [Termux](https://termux.dev/) — rather than as the Android app — hits two platform restrictions that the library currently expects the surrounding Java app to solve. I ran into both while trying to get [tailcat](https://github.com/tailscale/tailcat) working on a phone ([tailscale/tailcat#92](https://github.com/tailscale/tailcat/pull/92)), and @bradfitz suggested they belong here rather than in tailcat.

I have local workarounds for both, but they're both in the wrong place and I'd rather ask where you'd want them before sending anything.

Verified still present as of `v1.103.0-pre.0.20260904191346-5201273aec73`.

### 1. No `/etc/resolv.conf`, so every lookup fails

Android has no `/etc/resolv.conf` — DNS is served by the system resolver service rather than a config file, so nothing ever writes one. (This is not a Termux packaging gap: there is no package that supplies it, and any Go binary on the platform sees the same thing.) Go's pure resolver therefore falls back to `[::1]:53`, and every name lookup fails with `connection refused` before the client can reach the control plane or a DERP server.

There's nothing Android-specific in `net/dns` or `net/dnscache` covering this — the Android app doesn't need it, because it hands DNS configuration in from the Java side.

My workaround in tailcat was to point `net.DefaultResolver` at an explicit server when no `resolv.conf` exists. That's obviously not something a library can do in an `init()`, which is why I'm asking rather than sending a patch.

An honest open question: is patching the resolver even the right framing? `net/dnsfallback` already exists for bootstrapping when normal DNS is unavailable, so possibly the answer is that a CLI in this situation should be routed through the existing bootstrap path instead of touching `net.DefaultResolver` at all. I don't know that code well enough to say.

### 2. `net.Interfaces()` is blocked, so `netmon.New` fails outright

Android denies app UIDs both `NETLINK_ROUTE` ([golang/go#40569](https://github.com/golang/go/issues/40569), [#2293](https://github.com/tailscale/tailscale/issues/2293)) and `/proc/net`, so `net.Interfaces()` always fails. `netmon.netInterfaces` falls through to it when no alternate getter is registered:

```go
func netInterfaces() ([]Interface, error) {
	if altNetInterfaces != nil {
		return altNetInterfaces()
	}
	ifs, err := net.Interfaces()
	...
```

`RegisterInterfaceGetter` is exactly the hook for this, but it's documented as the Android *app* registering an implementation backed by the Java `NetworkInterface` APIs — which a standalone binary has no access to. So a CLI gets an error out of `netmon.New` and stops before anything else runs.

What I did in tailcat was register a substitute getter that reports a single synthetic interface, with addresses obtained by asking the kernel to pick a route for an outbound UDP socket (`net.Dial` on UDP performs no I/O, and Android permits it):

```go
func outboundIP(network, addr string) net.IP {
	c, err := net.Dialer{Timeout: 2 * time.Second}.Dial(network, addr)
	if err != nil {
		return nil
	}
	defer c.Close()
	ua, ok := c.LocalAddr().(*net.UDPAddr)
	if !ok || ua.IP.IsLoopback() || ua.IP.IsUnspecified() {
		return nil
	}
	return ua.IP
}
```

This is enough for magicsock to advertise a local endpoint. It is not enough for a full picture — with only one synthetic interface, connections in my testing stayed on DERP rather than upgrading to a direct path (though the test device was also behind CGNAT, so that's not a clean measurement).

The part I'm least sure about is how this should coexist with the real Android app. I gated my registration on `net.Interfaces()` actually failing, so an embedding app that registers its own getter wins — but that's a timing assumption about `init()` ordering that I wouldn't want to bet on inside this repo.

### What I'm asking

Where would you want each of these to live, if anywhere?

Some possibilities I can see, but you'll have better instincts:

- a `netmon` android-only fallback getter, used only when nothing else is registered
- something explicitly opt-in that a CLI calls, rather than anything automatic
- a documented "you are on your own, here's the hook" answer, in which case I'd be happy to send a doc comment on `RegisterInterfaceGetter` saying so

Happy to do the work on whichever shape you prefer.

### Reproducing

```
GOOS=android GOARCH=arm64 go build -buildmode=pie ./cmd/...
```

then push to a device and run under Termux. `-buildmode=pie` is required; ET_EXEC binaries are rejected by the loader with `has unexpected e_type: 2`.

Tested on a non-rooted Pixel 10 Pro, Android 17, Termux `googleplay.2026.06.21`.
