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
        CHROME_VERSION = '155.0.8059.84'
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
                    cat /etc/os-release 2>/dev/null || true
                    echo "uid=$(id -u)"
                    if command -v sudo > /dev/null 2>&1 && sudo -n true 2>/dev/null; then
                        echo "sudo: passwordless"
                    else
                        echo "sudo: unavailable"
                    fi
                    java -version
                    for tool in google-chrome chromium chromium-browser chromedriver unzip; do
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

        stage('Install Chrome for Testing') {
            steps {
                sh '''
                    set -e
                    base="https://storage.googleapis.com/chrome-for-testing-public/$CHROME_VERSION/linux64"
                    curl -fsSL -o "$WORKSPACE_TMP/chrome-headless-shell-linux64.zip" "$base/chrome-headless-shell-linux64.zip"
                    curl -fsSL -o "$WORKSPACE_TMP/chromedriver-linux64.zip" "$base/chromedriver-linux64.zip"
                    unzip -q -o "$WORKSPACE_TMP/chrome-headless-shell-linux64.zip" -d "$WORKSPACE_TMP"
                    unzip -q -o "$WORKSPACE_TMP/chromedriver-linux64.zip" -d "$WORKSPACE_TMP"
                    shell="$WORKSPACE_TMP/chrome-headless-shell-linux64/chrome-headless-shell"
                    packages="libglib2.0-0t64 libnss3 libnspr4 libdbus-1-3 libatk1.0-0 libatk-bridge2.0-0 libatspi2.0-0 libcups2t64 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2t64 libpango-1.0-0 libcairo2"
                    if ! "$shell" --version > /dev/null 2>&1; then
                        if [ "$(id -u)" -eq 0 ]; then
                            apt-get update -qq
                            apt-get install -y -qq $packages 2>/dev/null || apt-get install -y -qq $(echo $packages | sed 's/t64//g')
                        elif command -v sudo > /dev/null 2>&1 && sudo -n true 2>/dev/null; then
                            sudo apt-get update -qq
                            sudo apt-get install -y -qq $packages 2>/dev/null || sudo apt-get install -y -qq $(echo $packages | sed 's/t64//g')
                        else
                            echo "No root/sudo to install Chrome system libraries; missing:"
                            ldd "$shell" 2>/dev/null | grep 'not found' || true
                            exit 1
                        fi
                    fi
                    "$shell" --version
                    "$WORKSPACE_TMP/chromedriver-linux64/chromedriver" --version
                    if ! "$shell" --headless --disable-gpu --dump-dom about:blank > /dev/null 2> "$WORKSPACE_TMP/chrome-probe.err"; then
                        echo "Chrome launch without --no-sandbox FAILED:"
                        cat "$WORKSPACE_TMP/chrome-probe.err"
                    else
                        echo "Chrome launch without --no-sandbox OK"
                    fi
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
                    sh "./gradlew test --console=plain -DbaseUrl=https://github.com -Dbrowser=${params.BROWSER} -DbrowserSize=${params.BROWSER_SIZE} -Dheadless=true -Dchromeoptions.args=--no-sandbox \"-Dselenide.browserBinary=$WORKSPACE_TMP/chrome-headless-shell-linux64/chrome-headless-shell\" \"-Dwebdriver.chrome.driver=$WORKSPACE_TMP/chromedriver-linux64/chromedriver\" --rerun-tasks"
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
            archiveArtifacts artifacts: 'build/allure-results/**,build/allure-report/**,build/test-results/test/**', allowEmptyArchive: true
            script {
                try {
                    def stats = sh(returnStdout: true, script: '''
                        set +x
                        dir="build/test-results/test"
                        sum_attr() {
                            grep -ho "$1=\"[0-9]*\"" "$dir"/*.xml 2>/dev/null | grep -o '[0-9]*' | awk '{s += $1} END {print s + 0}'
                        }
                        if ls "$dir"/*.xml > /dev/null 2>&1; then found=1; else found=0; fi
                        echo "found=$found"
                        echo "tests=$(sum_attr tests)"
                        echo "failures=$(sum_attr failures)"
                        echo "errors=$(sum_attr errors)"
                        echo "skipped=$(sum_attr skipped)"
                    ''').trim().split('\n').collectEntries { line ->
                        def parts = line.split('=', 2)
                        [(parts[0]): parts[1]]
                    }
                    def success = currentBuild.currentResult == 'SUCCESS'
                    def branch = (env.GIT_BRANCH ?: 'unknown').replaceFirst(/^origin\//, '')
                    def commit = (env.GIT_COMMIT ?: 'unknown').take(7)
                    def lines = [
                        "${env.GIT_URL ?: 'unknown'} - ${success ? 'SUCCESS' : 'FAILURE'}",
                        'CI: Jenkins',
                        "Branch: ${branch}",
                        "Commit: ${commit}",
                    ]
                    if (stats.found == '1') {
                        def tests = (stats.tests ?: '0') as int
                        def failures = (stats.failures ?: '0') as int
                        def errors = (stats.errors ?: '0') as int
                        def skipped = (stats.skipped ?: '0') as int
                        def passed = Math.max(tests - failures - errors - skipped, 0)
                        lines << "Tests: ${tests} total | ${passed} passed | ${failures} failed | ${errors} errors | ${skipped} skipped"
                    } else {
                        lines << 'Tests: not run (no JUnit results)'
                        if (!success) {
                            lines << 'Result: build error before tests'
                        }
                    }
                    lines << env.BUILD_URL
                    writeFile file: 'telegram-message.txt', text: lines.join('\n')
                    def notifyRc = sh(returnStatus: true, script: '''
                        set +x
                        if [ -z "$TELEGRAM_BOT_TOKEN" ] || [ -z "$TELEGRAM_CHAT_ID" ]; then
                            echo "Telegram notification skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not set"
                            exit 0
                        fi
                        proxy_opt=""
                        proxy_auth=""
                        if [ -n "$TELEGRAM_PROXY" ]; then
                            proxy_opt="-x $TELEGRAM_PROXY"
                        fi
                        if [ -n "$PROXY_USER" ]; then
                            proxy_auth="--proxy-user $PROXY_USER"
                        fi
                        if [ -n "$PROXY_PASSWORD" ]; then
                            proxy_auth="$proxy_auth --proxy-password $PROXY_PASSWORD"
                        fi
                        if [ -n "$PROXY_USER" ]; then
                            echo "proxy user: set"
                        else
                            echo "proxy user: NOT set"
                        fi
                        if [ -n "$PROXY_PASSWORD" ]; then
                            echo "proxy password: set"
                        else
                            echo "proxy password: NOT set"
                        fi
                        code=$(curl -sS -o telegram-response.json -w "%{http_code}" -m 15 $proxy_opt $proxy_auth \
                            --data-urlencode "chat_id=$TELEGRAM_CHAT_ID" \
                            --data-urlencode "text@telegram-message.txt" \
                            "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/sendMessage") || {
                            echo "Telegram API request failed"
                            exit 1
                        }
                        if [ "$code" != "200" ]; then
                            echo "Telegram API HTTP error $code"
                            exit 1
                        fi
                        if ! grep -q '"ok":true' telegram-response.json; then
                            echo "Telegram API rejected the message"
                            exit 1
                        fi
                        echo "Telegram notification sent"
                    ''')
                    if (notifyRc != 0) {
                        echo "Telegram notification failed with exit code ${notifyRc}"
                        if (currentBuild.currentResult == 'SUCCESS') {
                            currentBuild.result = 'FAILURE'
                        }
                    }
                } catch (Throwable notifyError) {
                    echo "Telegram notification failed: ${notifyError}"
                    if (currentBuild.currentResult == 'SUCCESS') {
                        currentBuild.result = 'FAILURE'
                    }
                }
            }
        }
    }
}
