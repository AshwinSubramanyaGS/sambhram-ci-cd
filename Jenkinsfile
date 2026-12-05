
pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    environment {
        IMAGE_REPO = 'ghcr.io/ashwinsubramanyags/sambhram-ci-cd'
        GIT_BRANCH = 'main'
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

                    // Prevent Jenkins from rebuilding when its own
                    // GitOps manifest update triggers the GitHub webhook.
                    env.SKIP_PIPELINE =
                        commitMessage.startsWith('ci: deploy') ? 'true' : 'false'

                    if (env.SKIP_PIPELINE == 'true') {
                        echo 'GitOps deployment commit detected. Skipping CI stages.'
                    }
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

                    docker build \
                      -t "$IMAGE_REPO:$BUILD_NUMBER" \
                      -t "$IMAGE_REPO:latest" .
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
                      "$IMAGE_REPO:$BUILD_NUMBER" \
                      python -c "from app import app; c=app.test_client(); r=c.get('/health'); assert r.status_code == 200; print(r.json)"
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
                          -u "$GHCR_USER" --password-stdin

                        docker push "$IMAGE_REPO:$BUILD_NUMBER"
                        docker push "$IMAGE_REPO:latest"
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
                        usernameVariable: 'GIT_USER',
                        passwordVariable: 'GIT_TOKEN'
                    )
                ]) {
                    sh '''
                        set -eu
                        set +x

                        # Update the Kubernetes image reference.
                        sed -i -E \
                            "s|^[[:space:]]*image:.*|          image: ${IMAGE_REPO}:${BUILD_NUMBER}|" \
                            k8s/app/deployment.yaml

                        # Update the displayed application version.
                        sed -i "/- name: APP_VERSION/{n;s|value:.*|              value: \\\"${BUILD_NUMBER}\\\"|;}" \
                        k8s/app/deployment.yaml

                        git config user.name "Jenkins CI"
                        git config user.email "jenkins@example.invalid"

                        git add k8s/app/deployment.yaml

                        if git diff --cached --quiet; then
                            echo "No manifest changes to commit."
                            exit 0
                        fi

                        git commit -m "ci: deploy ${IMAGE_REPO}:${BUILD_NUMBER}"

                        # Use Git's askpass mechanism instead of putting
                        # the token directly in the remote URL.
                        ASKPASS_FILE="$(mktemp)"

                        cat > "$ASKPASS_FILE" <<'EOF'
#!/bin/sh
case "$1" in
    *Username*) printf '%s\\n' "$GIT_USER" ;;
    *Password*) printf '%s\\n' "$GIT_TOKEN" ;;
esac
EOF

                        chmod 700 "$ASKPASS_FILE"

                        GIT_ASKPASS="$ASKPASS_FILE" \
                        GIT_TERMINAL_PROMPT=0 \
                        git push origin "HEAD:${GIT_BRANCH}"

                        rm -f "$ASKPASS_FILE"
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker logout ghcr.io >/dev/null 2>&1 || true'
        }

        success {
            echo 'Image published to GHCR and GitOps manifest updated.'
            echo 'Argo CD will reconcile the Kubernetes deployment.'
        }
    }
}
