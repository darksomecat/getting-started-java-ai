pipeline {
    agent { label 'java' }

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    parameters {
        choice(name: 'BROWSER', choices: ['chrome'], description: 'Browser')
        string(name: 'BROWSER_SIZE', defaultValue: '1920x1080', description: 'Browser window size, WIDTHxHEIGHT')
    }

    environment {
        ALLURE_VERSION = '2.46.1'
        ALLURE_SHA256 = '37428164f310c8d137cfdd2c3a25d049b233261ddab13e1bd4dfd7627b5cbf8d'
    }

    stages {
        stage('Validate parameters') {
            steps {
                script {
                    if (params.BROWSER != 'chrome') {
                        error("Unsupported browser: ${params.BROWSER}; only chrome is available")
                    }
                    if (!(params.BROWSER_SIZE ==~ /^[0-9]{3,4}x[0-9]{3,4}$/)) {
                        error('browserSize must match WIDTHxHEIGHT, e.g. 1920x1080')
                    }
                }
            }
        }

        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Show tool versions') {
            steps {
                sh '''
                    java -version
                    for tool in google-chrome chromium chromium-browser chromedriver python3; do
                        path=$(command -v "$tool" 2>/dev/null || true)
                        if [ -n "$path" ]; then
                            echo "$tool: $path ($("$path" --version 2>/dev/null || echo 'version unknown'))"
                        else
                            echo "$tool: not found"
                        fi
                    done
                '''
            }
        }

        stage('Compile tests') {
            steps {
                sh 'chmod +x gradlew && ./gradlew testClasses --console=plain'
            }
        }

        stage('Run UI tests') {
            steps {
                catchError(buildResult: 'UNSTABLE', stageResult: 'UNSTABLE') {
                    sh "./gradlew test --console=plain -DbaseUrl=https://github.com -Dbrowser=${params.BROWSER} -DbrowserSize=${params.BROWSER_SIZE} -Dheadless=true --rerun-tasks"
                }
            }
        }

        stage('Generate Allure report') {
            steps {
                sh '''
                    set -e
                    if ! ls build/allure-results/*-result.json > /dev/null 2>&1; then
                        echo "No Allure test results in build/allure-results; the report is not generated"
                        exit 1
                    fi
                    archive="$WORKSPACE_TMP/allure-commandline-$ALLURE_VERSION.tgz"
                    curl -fsSL -o "$archive" "https://repo.maven.apache.org/maven2/io/qameta/allure/allure-commandline/$ALLURE_VERSION/allure-commandline-$ALLURE_VERSION.tgz"
                    echo "$ALLURE_SHA256  $archive" | sha256sum --check --strict
                    tar -xzf "$archive" -C "$WORKSPACE_TMP"
                    "$WORKSPACE_TMP/allure-$ALLURE_VERSION/bin/allure" generate build/allure-results --clean -o build/allure-report
                '''
            }
        }
    }

    post {
        always {
            junit testResults: 'build/test-results/test/*.xml', allowEmptyResults: true
            archiveArtifacts artifacts: 'build/allure-results/**,build/allure-report/**', allowEmptyArchive: true
            script {
                def notifyStatus = currentBuild.currentResult == 'SUCCESS' ? 'success' : 'failure'
                try {
                    withCredentials([
                        string(credentialsId: 'telegram-bot-token', variable: 'TELEGRAM_BOT_TOKEN'),
                        string(credentialsId: 'telegram-chat-id', variable: 'TELEGRAM_CHAT_ID')
                    ]) {
                        withEnv([
                            'NOTIFY_CI=Jenkins',
                            "NOTIFY_BUILD_STATUS=${notifyStatus}",
                            "NOTIFY_RUN_URL=${BUILD_URL}"
                        ]) {
                            def notifyRc = sh(returnStatus: true, script: '''
                                if ! command -v python3 > /dev/null 2>&1; then
                                    echo "python3 not found on agent; Telegram notification skipped"
                                    exit 0
                                fi
                                export NOTIFY_PROJECT="$(git config --get remote.origin.url)"
                                export NOTIFY_BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "${GIT_BRANCH:-unknown}")"
                                export NOTIFY_COMMIT="$(git rev-parse --short HEAD)"
                                python3 scripts/telegram_notify.py
                            ''')
                            if (notifyRc != 0) {
                                echo "Telegram notification failed with exit code ${notifyRc}"
                                if (currentBuild.currentResult == 'SUCCESS') {
                                    currentBuild.result = 'FAILURE'
                                }
                            }
                        }
                    }
                } catch (notifyError) {
                    echo "Telegram notification failed: ${notifyError}"
                    if (currentBuild.currentResult == 'SUCCESS') {
                        currentBuild.result = 'FAILURE'
                    }
                }
            }
        }
    }
}
