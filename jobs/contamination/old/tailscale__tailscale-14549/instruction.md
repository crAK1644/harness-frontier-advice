tailcfg: clean up unused User fields

`User.LoginName` and `User.LoginIDs` look unused in both the client & server.

Remove them, after verifying old clients don't need them set for some reason.

