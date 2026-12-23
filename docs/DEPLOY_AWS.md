# Put ELITE-X on AWS

One EC2 server runs everything. That is enough for one person or a small group. You pay AWS for the server, disk and public IP address while they exist; check the [EC2 price list](https://aws.amazon.com/ec2/pricing/on-demand/) for your region.

1. **Launch a server.** EC2, Launch instance: Ubuntu 24.04, `t3.small` (2 GB) or larger, 30 GB gp3 disk with encryption on.
2. **Security group.** Allow 80 and 443 from anywhere, and 22 from your own IP only. Open nothing else.
3. **Fixed address.** Allocate an Elastic IP, attach it, and point your domain's A record at it.
4. **Install Docker.** Connect by SSH, follow [Docker's Ubuntu steps](https://docs.docker.com/engine/install/ubuntu/), then add swap so the build has room:
   ```sh
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```
5. **Get the code and settings.**
   ```sh
   git clone <your repository address> elite-x && cd elite-x
   cp .env.example .env && chmod 600 .env && nano .env
   ```
   Fill in `JWT_SECRET`, `POSTGRES_PASSWORD`, `SETUP_CODE`, `TWELVEDATA_API_KEY` and `DOMAIN`.
6. **Start.**
   ```sh
   sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```
   Caddy fetches the HTTPS certificate once the domain resolves. Open `https://your-domain` and create the owner account with your setup code.

## Look after it

- **Back up daily** and copy the file off the server, for example to a private S3 bucket:
  ```sh
  mkdir -p backups && sudo docker compose exec -T db pg_dump -U elitex -Fc elitex > backups/$(date +%F).dump
  ```
- **Restore** with the API stopped: `sudo docker compose exec -T db pg_restore -U elitex -d elitex --clean --if-exists < backups/FILE.dump`
- **Update:** back up, `git pull`, then run the start command again. Database changes apply on start.
- **Logs:** `sudo docker compose logs -f api`
- **Set an AWS budget alert** so a surprise bill cannot build up.
