# Sambhram CI/CD: Flask + Jenkins + GHCR + Ansible + K3s + Argo CD + Grafana

Repository: https://github.com/AshwinSubramanyaGS/sambhram-ci-cd.git

Container image: `ghcr.io/ashwinsubramanyags/sambhram-ci-cd`

## Important architecture decisions for this environment

- **GHCR instead of Docker Hub:** Jenkins publishes to `ghcr.io/ashwinsubramanyags/sambhram-ci-cd`.
- **No Docker installation on Ubuntu Kubernetes target:** K3s includes containerd and uses it to pull/run OCI images. Do not install Docker Engine on the target just for Kubernetes.
- **Ansible remains on WSL Ubuntu:** use the existing SSH inventory and key from the Ansible/Nginx lab.
- **Jenkins runs on Windows Docker Desktop:** first verify whether its container can reach a Docker daemon. The official Jenkins image does not include Docker CLI by default.
- **Public package is simplest for this lab:** after the first successful push to GHCR, set the package visibility to Public so K3s can pull it without an imagePullSecret. Keep the source repository public too if Argo CD will clone it without credentials.

## Step 0 — Read-only environment verification (do this before installing anything)

### A. Windows PowerShell

```powershell
wsl -l -v
docker version
docker ps --format "table {.Names}\t{.Image}\t{.Status}\t{.Ports}"
```

Find the Jenkins container name in the `docker ps` output. Then run (replace `jenkins` if its name differs):

```powershell
docker inspect jenkins --format "Image={{.Config.Image}}"
docker inspect jenkins --format "Mounts={{json .Mounts}}"
docker inspect jenkins --format "Env={{json .Config.Env}}"
docker exec jenkins sh -lc "command -v docker || echo DOCKER_CLI_MISSING; command -v git || echo GIT_MISSING; id"
```

If the container is named differently, substitute its actual name. These commands inspect only; they do not change the container.

### B. WSL Ubuntu (Ansible control node)

```bash
ansible --version
ansible-inventory -i ~/ansible-jam/hosts.ini --list
ansible all -i ~/ansible-jam/hosts.ini -m ping -K
```

Use the inventory path you actually have. If the last command works, SSH/Ansible connectivity is already good.

### C. Check the existing Ubuntu target(s)

From WSL, run this against each target (replace username/IP with your real values):

```bash
ssh student@192.168.0.117 '
  echo "=== OS ==="
  cat /etc/os-release
  echo "=== CPU/RAM ==="
  nproc
  free -h
  echo "=== Disk ==="
  df -h /
  echo "=== systemd ==="
  systemctl is-system-running || true
  echo "=== container runtimes ==="
  command -v docker || true
  command -v containerd || true
  command -v k3s || true
  echo "=== network ==="
  ip -br address
'
```

It is expected that `docker`, `containerd`, and `k3s` may not be installed yet. We will install K3s using Ansible in a later step. For a comfortable single-node demo with Prometheus/Grafana, prefer 4 CPU cores and 8 GB RAM; the K3s server's published baseline is lower, but monitoring adds workload.

### D. Stop and share the verification output

Do not install K3s, change Jenkins, or modify the target yet. Share:
1. `docker ps` output (you may redact unrelated container names).
2. The Jenkins `docker exec ...` output.
3. The WSL Ansible ping result.
4. The target OS, CPU/RAM and disk output.

We will choose the safest Jenkins Docker build arrangement based on those results, then provision K3s with Ansible.

---

# DevOps Flask + Jenkins + Ansible + K3s + Argo CD + Grafana demo

A small training lab focused on DevOps workflows rather than application development.

## Topology

- Windows + Docker Desktop: existing Jenkins controller
- WSL2 Ubuntu: existing Ansible control node and kubectl/Helm client
- Wired Ubuntu target: single-node K3s server
- GitHub: source code and Kubernetes desired state
- GitHub Container Registry (GHCR): container image registry
- Argo CD: GitOps deployment
- Prometheus + Grafana: metrics and dashboards

## 0. Before starting

1. Confirm the Ubuntu target is reachable from WSL using the existing SSH key.
2. K3s itself has modest minimum requirements; for the combined application and monitoring stack, 4 CPU cores and 8 GB RAM is a more comfortable lab target.
3. Ubuntu 20.04 is past standard support. This may work in the existing lab, but prefer Ubuntu 22.04/24.04 for a fresh target.
4. Create a GitHub repository named `devops-flask-demo` and push these files to its root.
5. Replace `YOUR_GITHUB_USERNAME` in `argocd/application.yaml`.
6. Replace `GITHUB_USERNAME` in `k8s/app/deployment.yaml` with your lowercase GitHub username before the first deployment. The Jenkins pipeline publishes images to `ghcr.io/<github-username>/devops-flask-demo`.

## 1. Provision K3s with Ansible

From WSL Ubuntu, use your existing inventory and add a dedicated group for one Kubernetes server:

```ini
[k3s_server]
192.168.0.117 ansible_user=student ansible_become=yes ansible_python_interpreter=/usr/bin/python3.9 k3s_api_ip=192.168.0.117
```

Use your actual target IP and username, and set `k3s_api_ip` to that same reachable LAN IP. The playbook adds it as a K3s TLS SAN so kubectl can validate the API certificate. Keep your existing `[web]` group if it is used by the Nginx exercise.

Run:

```bash
ansible k3s_server -i ~/ansible-jam/hosts.ini -m ping -K
ansible-playbook -i ~/ansible-jam/hosts.ini ansible/install-k3s.yml -K
```

The playbook fetches the K3s kubeconfig to `artifacts/k3s.yaml`. Replace the loopback API address with the Ubuntu target's reachable LAN address:

```bash
sed -i 's/127.0.0.1/192.168.0.117/g' artifacts/k3s.yaml
chmod 600 artifacts/k3s.yaml
export KUBECONFIG="$PWD/artifacts/k3s.yaml"
kubectl get nodes -o wide
```

Use your actual target IP. Keep this kubeconfig private: it grants cluster-admin access. If UFW is active, allow TCP 6443 from the lab network only; do not expose the Kubernetes API to the public internet.

## 2. Install Helm and the monitoring stack

Install Helm on WSL using the official Helm installation instructions. Then run:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  -f monitoring/values.yaml

kubectl get pods -n monitoring
```

The chart installs Prometheus, Grafana, node exporter and Kubernetes state metrics. Alertmanager is disabled to keep the demo smaller.

For a lab only, Grafana's demo password is in `monitoring/values.yaml`. Change it before exposing Grafana beyond localhost.

## 3. Install Argo CD

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

kubectl get pods -n argocd
```

Edit the GitHub repository URL in `argocd/application.yaml`, then:

```bash
kubectl apply -f argocd/application.yaml
kubectl get applications -n argocd
```

Use a public GitHub repository and public GHCR package for the simplest setup. For a private repository, configure repository credentials in Argo CD; for a private GHCR package, also create a Kubernetes imagePullSecret.

## 4. Configure Jenkins

Your existing Jenkins container needs:
- Docker CLI
- Access to a Docker daemon
- Git CLI
- Pipeline and Git plugins

The official Jenkins image does not include Docker CLI by default. Follow Jenkins' official Docker installation guidance to build a custom Jenkins image with Docker CLI. A Docker socket mount is another option for an isolated disposable lab, but it gives Jenkins powerful control over the host Docker daemon. Do not use that pattern for an untrusted or production Jenkins controller.

Verify from a Pipeline shell step:

```bash
docker version
git --version
```

Create credentials under **Manage Jenkins → Credentials**:

| ID | Type | Values |
|---|---|---|
| `ghcr-creds` | Username with password | GitHub username + PAT with `write:packages` permission |
| `github-push-creds` | Username with password | GitHub username + Personal Access Token with repository contents write access |

Use a classic PAT for GHCR authentication. Jenkins needs `write:packages`; the Kubernetes nodes need no registry token if you make the GHCR container package public. For a private image, create a Kubernetes imagePullSecret using a separate token with `read:packages`. Do not put tokens directly in the Jenkinsfile.

Create **New Item → Pipeline**:
1. Select **Pipeline script from SCM → Git**.
2. Enter your repository URL and branch `main`.
3. Set Script Path to `Jenkinsfile`.
4. Configure a GitHub webhook or SCM polling.

The pipeline logs in to GHCR, builds and smoke-tests the image, pushes a build-number tag and `latest`, then updates the image tag and displayed application version in `k8s/app/deployment.yaml` and pushes that Git change. Argo CD detects the changed desired state and deploys it.

For the first run, ensure an image already exists in GHCR before applying the Argo CD Application. You can run Jenkins once to publish it, or manually build/push an initial image and put its tag in the manifest.

## 5. Verify the deployment

```bash
kubectl get applications -n argocd
kubectl get pods -n devops-demo
kubectl get svc -n devops-demo
kubectl rollout status deployment/devops-flask-demo -n devops-demo
```

Expose the app locally:

```bash
kubectl port-forward -n devops-demo svc/devops-flask-demo 8081:80
```

Browse to `http://localhost:8081`. Also try `/health` and `/metrics`.

## 6. Open the dashboards

Run each port-forward in a separate WSL terminal.

Argo CD:

```bash
kubectl port-forward -n argocd svc/argocd-server 8080:443
kubectl get secret argocd-initial-admin-secret -n argocd \
  -o jsonpath="{.data.password}" | base64 -d; echo
```

Open `https://localhost:8080`. The username is `admin`.

Grafana:

```bash
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

Open `http://localhost:3000` (username `admin`; password from `monitoring/values.yaml`).

Prometheus:

```bash
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090
```

Open `http://localhost:9090`.

## 7. Classroom demo sequence

1. Show the running Flask app and `/health`.
2. Explain the Dockerfile at a high level.
3. Commit a change to the welcome message.
4. Show Jenkins checkout, build, smoke test and GHCR push.
5. Show Jenkins updating the image tag in Git.
6. Show Argo CD detecting the Git change and syncing.
7. Watch Kubernetes replace the pods with `kubectl get pods -w`.
8. Refresh the application and show the new version.
9. Open Grafana and show Kubernetes node/pod dashboards.
10. Query `demo_http_requests_total` in Prometheus after making a few requests.

## Troubleshooting

- `docker: not found` in Jenkins: Docker CLI is missing inside the Jenkins container.
- Docker CLI cannot connect: Jenkins has no Docker daemon endpoint/socket configured.
- `ImagePullBackOff`: check the image name/tag and whether the image is public or an imagePullSecret is configured.
- Argo CD `OutOfSync`: check repository URL, branch, path and YAML validity.
- K3s API unreachable: check kubeconfig server address and TCP 6443 reachability.
- ServiceMonitor not discovered: check Prometheus Operator, the `release: monitoring` label and the Service labels.
- Pods Pending or OOMKilled: reduce replicas/monitoring footprint or provide more RAM.

## Notes

This is a learning environment, not a production reference architecture. Pin chart and image versions, rotate demo credentials, use TLS and proper secret management, restrict network access, and separate CI credentials from cluster-admin credentials for real deployments.
