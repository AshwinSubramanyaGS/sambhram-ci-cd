
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    environment {
        IMAGE_REPO = 'ghcr.io/ashwinsubramanyags/sambhram-ci-cd'
        GIT_BRANCH = 'main'
        SKIP_PIPELINE = 'false'
    }

    stages {

        stage('Checkout') {
            steps {
                checkout scm

                script {
                    def commitMessage = sh(
                        script: 'git log -1 --pretty=%s',
                        returnStdout: true
                    ).trim()

                    env.SKIP_PIPELINE =
                        commitMessage.startsWith('ci: deploy') ? 'true' : 'false'

                    echo "Latest commit: ${commitMessage}"
                    echo "Skip pipeline: ${env.SKIP_PIPELINE}"
                }
            }
        }

        stage('Build Docker Image') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                sh '''
                    set -eu

                    echo "Building ${IMAGE_REPO}:${BUILD_NUMBER}"

                    docker build \
                      -t "${IMAGE_REPO}:${BUILD_NUMBER}" \
                      -t "${IMAGE_REPO}:latest" .
                '''
            }
        }

        stage('Smoke Test') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                sh '''
                    set -eu

                    docker run --rm \
                      "${IMAGE_REPO}:${BUILD_NUMBER}" \
                      python -c "
from app import app

client = app.test_client()

health = client.get('/health')
assert health.status_code == 200
assert health.json.get('status') == 'healthy'

home = client.get('/')
assert home.status_code == 200
assert b'DevOps Demo Platform' in home.data

metrics = client.get('/metrics')
assert metrics.status_code == 200
assert b'demo_http_requests_total' in metrics.data

print('Health endpoint: PASS')
print('HTML dashboard: PASS')
print('Prometheus metrics: PASS')
"
                '''
            }
        }

        stage('Push Image to GHCR') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'ghcr-creds',
                        usernameVariable: 'GHCR_USER',
                        passwordVariable: 'GHCR_TOKEN'
                    )
                ]) {
                    sh '''
                        set -eu
                        set +x

                        echo "$GHCR_TOKEN" | docker login ghcr.io \
                          -u "$GHCR_USER" \
                          --password-stdin

                        docker push "${IMAGE_REPO}:${BUILD_NUMBER}"
                        docker push "${IMAGE_REPO}:latest"
                    '''
                }
            }
        }

        stage('Update GitOps Manifest') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'github-push-creds',
                        usernameVariable: 'GITHUB_USER',
                        passwordVariable: 'GITHUB_TOKEN'
                    )
                ]) {
                    sh '''
                        set -eu
                        set +x

                        MANIFEST="k8s/app/deployment.yaml"
                        IMAGE="${IMAGE_REPO}:${BUILD_NUMBER}"

                        echo "Updating image reference..."

                        IMAGE_COUNT=$(grep -Ec '^[[:space:]]*image:' "$MANIFEST")
                        VERSION_COUNT=$(grep -A1 '^[[:space:]]*- name: APP_VERSION' "$MANIFEST" | grep -Ec '^[[:space:]]*value:')

                        if [ "$IMAGE_COUNT" -ne 1 ]; then
                            echo "Expected one image field; found $IMAGE_COUNT"
                            exit 1
                        fi

                        if [ "$VERSION_COUNT" -ne 1 ]; then
                            echo "Expected one APP_VERSION value; found $VERSION_COUNT"
                            exit 1
                        fi

                        # Update the image while preserving indentation.
                        sed -i -E \
                          "s|^([[:space:]]*image:[[:space:]]*).*$|\\1${IMAGE}|" \
                          "$MANIFEST"

                        # Update APP_VERSION while preserving indentation.
                        sed -i -E \
                          "/- name: APP_VERSION/{n;s|^([[:space:]]*value:[[:space:]]*).*$|\\1\\"${BUILD_NUMBER}\\"|;}" \
                          "$MANIFEST"

                        echo "Updated deployment manifest:"
                        cat "$MANIFEST"

                        git diff --check

                        git config user.name "Jenkins CI"
                        git config user.email "jenkins@example.invalid"

                        git add "$MANIFEST"

                        if git diff --cached --quiet; then
                            echo "No manifest changes to commit."
                            exit 0
                        fi

                        git diff --cached --check

                        git commit -m "ci: deploy ${IMAGE}"

                        ASKPASS_FILE=$(mktemp)

                        trap 'rm -f "$ASKPASS_FILE"' EXIT

                        cat > "$ASKPASS_FILE" <<'EOF'
#!/bin/sh
case "$1" in
    *Username*) echo "$GITHUB_USER" ;;
    *Password*) echo "$GITHUB_TOKEN" ;;
    *) exit 1 ;;
esac
EOF

                        chmod 700 "$ASKPASS_FILE"

                        GIT_ASKPASS="$ASKPASS_FILE" \
                        GIT_TERMINAL_PROMPT=0 \
                        git push origin "HEAD:${GIT_BRANCH}"

                        echo "GitOps manifest pushed successfully."
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker logout ghcr.io || true'
        }

        success {
            echo 'CI pipeline completed successfully.'
            echo 'Image published to GHCR.'
            echo 'GitOps manifest updated.'
            echo 'Argo CD will reconcile the Kubernetes deployment.'
        }

        failure {
            echo 'Pipeline failed. Review the stage logs.'
        }
    }
}
