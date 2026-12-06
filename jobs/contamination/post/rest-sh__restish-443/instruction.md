redirect_uri setting for oauth configuration

The API I'm trying to use restish with is using a Keycloak client that only whitelists a few redirect URLs:

* the actual expected hostname of the real app
* a test hostname, `<appname>.localhost:3000` (originally for frontend people to run local UI instances on).

With other tools I usually set `redirect_url` or the local equivalent to that and that works fine. With restish, there doesn't seem to be a way to do that (anymore? #229 apparently added this in an old version) so I get Keycloak's "sorry, bad redirect_uri" error page since localhost:8484 does not match. I can't get extra redirect URLs to be whitelisted on this Keycloak client, so I'm stuck.

My current config, anonymized:

```json
{"apis":{
    "foo-dev": {
      "base_url": "https://foo-dev-api.corp.org/",
      "spec_url": "https://foo-dev-api.corp.org/api-docs/openapi.yaml",
      "profiles": {
        "default": {
          "auth": {
            "type": "oauth-authorization-code",
            "params": {
              "authorize_url": "https://keycloak-auth-dev.corp.org/auth/realms/forgotten/protocol/openid-connect/auth",
              "client_id": "foo-ui",
              "token_url": "https://keycloak-auth-dev.corp.org/auth/realms/forgotten/protocol/openid-connect/token"
            }
          },
          "credentials": {
            "keycloak": {
              "auth": {
                "type": "oauth-authorization-code",
                "params": {
                  "authorize_url": "https://keycloak-auth-dev.corp.org/auth/realms/forgotten/protocol/openid-connect/auth",
                  "client_id": "foo-ui",
                  "token_url": "https://keycloak-auth-dev.corp.org/auth/realms/forgotten/protocol/openid-connect/token"
                }
              }
            }
          }
        }
      }
    }
  }}
```

Adding `redirect_uri` in either params block did nothing. Adding `redirect_url` did append it to the Keycloak query string, but since it's not proper OIDC/OAuth2 it gets ignored.
I see the intended settings `redirect_scheme`, `redirect_port`, `redirect_path` etc but none of them help me since none control the hostname.