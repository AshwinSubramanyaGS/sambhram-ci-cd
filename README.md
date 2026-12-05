# DevOps Flask + Jenkins + Ansible + K3s + Argo CD + Grafana demo

A small training lab focused on DevOps workflows rather than application development.

## Topology

- Windows + Docker Desktop: existing Jenkins controller
- WSL2 Ubuntu: existing Ansible control node and kubectl/Helm client
- Wired Ubuntu target: single-node K3s server
- GitHub: source code and Kubernetes desired state
- Docker Hub: container image registry
- Argo CD: GitOps deployment
- Prometheus + Grafana: metrics and dashboards

## 0. Before starting

1. Confirm the Ubuntu target is reachable from WSL using the existing SSH key.
2. K3s itself has modest minimum requirements; for the combined application and monitoring stack, 4 CPU cores and 8 GB RAM is a more comfortable lab target.
3. Ubuntu 20.04 is past standard support. This may work in the existing lab, but prefer Ubuntu 22.04/24.04 for a fresh target.
4. Create a GitHub repository named `devops-flask-demo` and push these files to its root.
5. Replace `YOUR_GITHUB_USERNAME` in `argocd/application.yaml`.
6. Replace `DOCKERHUB_USERNAME` in `k8s/app/deployment.yaml` with your Docker Hub username before the first deployment.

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

Use a public GitHub repository for the simplest setup. For a private repository, configure repository credentials in Argo CD.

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
| `dockerhub-creds` | Username with password | Docker Hub username + access token |
| `github-push-creds` | Username with password | GitHub username + Personal Access Token with repository contents write access |

Use narrowly scoped tokens. Do not put tokens directly in the Jenkinsfile.

Create **New Item → Pipeline**:
1. Select **Pipeline script from SCM → Git**.
2. Enter your repository URL and branch `main`.
3. Set Script Path to `Jenkinsfile`.
4. Configure a GitHub webhook or SCM polling.

The pipeline builds and smoke-tests the image, pushes a build-number tag and `latest`, then updates the image tag and displayed application version in `k8s/app/deployment.yaml` and pushes that Git change. Argo CD detects the changed desired state and deploys it.

For the first run, ensure an image already exists in Docker Hub before applying the Argo CD Application. You can run Jenkins once to publish it, or manually build/push an initial image and put its tag in the manifest.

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
4. Show Jenkins checkout, build, smoke test and Docker Hub push.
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
