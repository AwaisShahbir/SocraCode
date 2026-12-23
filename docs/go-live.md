# Going live

The website and the server run together on one Ubuntu server with Docker. The extension goes to the VS Code Marketplace. All of it can be free.

Why one server: student programs run in Docker, which most free app hosts do not allow. And with one address, the browser keeps the sign-in cookie safely on our own site.

## Part 1: a free server

You need Ubuntu 24.04, at least 1 GB of memory (2 GB or more is better) and 20 GB of disk. Both kinds of processor work (x64 and Arm). Use a server that does nothing else.

| Offer | Good | Not so good |
|---|---|---|
| **Azure for Students** (recommended) | No credit card, only a university email | Free machines have 1 GB of memory; bigger ones use up the student credit |
| **Oracle Cloud Always Free** | Much more memory | Needs a card to sign up; often no free machine available; machines that do nothing may be taken back |

Offers change. Check the page of the provider before you sign up, and set a spending alert.

1. Create the account and a virtual machine with Ubuntu 24.04. Choose "SSH key" for signing in and keep the key file private.
2. Open these ports in the network settings: 22 (only from your own address), 80 and 443.
3. Give it a name. Azure: open the machine's public IP address and set a "DNS name label"; you get something like `socracode.westeurope.cloudapp.azure.com`. Elsewhere: make a free name at duckdns.org and enter the server's IP address.

## Part 2: website and server

Sign in to the server, then:

```bash
git clone https://github.com/AwaisShahbir/SocraCode.git
cd SocraCode
sudo bash deploy/setup.sh YOUR-NAME
```

`YOUR-NAME` is the name from step 3, without `https://`. The script installs Docker, makes a secret key, builds everything, gets the HTTPS certificate and turns on a daily backup. It ends with `Online: https://...`.

| Task | On the server, in the folder SocraCode |
|---|---|
| Update | `git pull && sudo bash deploy/setup.sh` |
| See messages | `sudo docker compose logs --tail 50 backend` |
| Someone forgot their password | `sudo docker compose exec backend python -m app.admin reset-password EMAIL` |
| Make a backup now | `sudo docker compose exec backend python -m app.admin backup` |
| Copy the backups out | `sudo docker compose cp backend:/data/backups ./backups` |
| Stop | `sudo docker compose down` (never add `-v`, it deletes all accounts) |

Backups are kept on the same server, so copy them to another place now and then.

**Check after the start:** open the site, create an account, run a Python, a Java and a C++ program, and open a hint. `https://YOUR-NAME/api/health` must say `"model_loaded": true`.

## Part 3: the extension

Do this after part 2, because the extension needs the address of the server.

1. Open <https://marketplace.visualstudio.com/manage> and sign in with a Microsoft account. Create a publisher. Its ID cannot be changed later.
2. In the folder `extension` run:
   ```powershell
   npm install
   npm run release -- https://YOUR-NAME/api YOUR-PUBLISHER-ID
   ```
   This checks the server, puts both into the package and builds the `.vsix` file.
3. On the page from step 1 choose **New extension > Visual Studio Code** and upload the `.vsix` file. It appears in the Marketplace after Microsoft's automatic check.

For every later version, first raise `version` in `extension/package.json`.

## Before real students use it

- The names of instructors are not checked. Tell students to use a class code only if their teacher gave it to them.
- Tell people what is stored. It is written under Settings > Privacy.
- Whoever controls the server can read everything on it. Keep it updated: `sudo apt update && sudo apt upgrade`.
