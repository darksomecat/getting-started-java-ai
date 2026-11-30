pipeline {
    agent { label 'java' }

    options {
        timestamps()
        timeout(time: 30, unit: 'MINUTES')
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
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
                    "$WORKSPACE_TMP/chrome-headless-shell-linux64/chrome-headless-shell" --version
                    "$WORKSPACE_TMP/chromedriver-linux64/chromedriver" --version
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
                    sh "./gradlew test --console=plain -DbaseUrl=https://github.com -Dbrowser=${params.BROWSER} -DbrowserSize=${params.BROWSER_SIZE} -Dheadless=true \"-Dselenide.browserBinary=$WORKSPACE_TMP/chrome-headless-shell-linux64/chrome-headless-shell\" \"-Dwebdriver.chrome.driver=$WORKSPACE_TMP/chromedriver-linux64/chromedriver\" --rerun-tasks"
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
                    def totals = [tests: 0, failures: 0, errors: 0, skipped: 0]
                    def found = false
                    def problems = []
                    findFiles(glob: 'build/test-results/test/*.xml').each { file ->
                        try {
                            def root = new XmlParser(false, false).parse("${WORKSPACE}/${file.path}")
                            def suites = root.name() == 'testsuite' ? [root] : (root.name() == 'testsuites' ? root.'testsuite' : [])
                            if (!suites) {
                                problems << "${file.path}: no <testsuite> elements"
                                return
                            }
                            found = true
                            suites.each { suite ->
                                totals.tests += (suite.@tests ?: '0') as int
                                totals.failures += (suite.@failures ?: '0') as int
                                totals.errors += (suite.@errors ?: '0') as int
                                totals.skipped += (suite.@skipped ?: '0') as int
                            }
                        } catch (parseError) {
                            problems << "${file.path}: invalid XML"
                        }
                    }
                    problems.each { echo "warning: ${it}" }
                    def success = currentBuild.currentResult == 'SUCCESS'
                    def branch = (env.GIT_BRANCH ?: 'unknown').replaceFirst(/^origin\//, '')
                    def commit = (env.GIT_COMMIT ?: 'unknown').take(7)
                    def lines = [
                        "${env.GIT_URL ?: 'unknown'} - ${success ? 'SUCCESS' : 'FAILURE'}",
                        'CI: Jenkins',
                        "Branch: ${branch}",
                        "Commit: ${commit}",
                    ]
                    if (found) {
                        def passed = Math.max(totals.tests - totals.failures - totals.errors - totals.skipped, 0)
                        lines << "Tests: ${totals.tests} total | ${passed} passed | ${totals.failures} failed | ${totals.errors} errors | ${totals.skipped} skipped"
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
                        if [ -n "$TELEGRAM_PROXY" ]; then
                            proxy_opt="-x $TELEGRAM_PROXY"
                        fi
                        code=$(curl -sS -o telegram-response.json -w "%{http_code}" -m 15 $proxy_opt \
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
