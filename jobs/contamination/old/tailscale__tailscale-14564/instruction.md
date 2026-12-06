controlclient sometimes keeps attempting to use HTTPS with a local control server

Blocker identified as part of our automated testing efforts for the tvOS client. 

When starting the client with an auth-key and a custom coordination server matching the format `http://192.168.x.y` (a control instance running on the LAN), sometimes the client keeps attempting to use HTTPS even though that's not possible since the control server is running locally. I tracked this down to `forceNoise443()` in our Dialer implementation, where we force the HTTPS port to be used if there was a recent Noise dial. However, that doesn't account for the case where the control server does not support HTTPS.

https://github.com/tailscale/tailscale/blob/cc4aa435eff873510f7e86e55ead12d7bd6d2346/control/controlhttp/client.go#L274-L283

cc @bradfitz 