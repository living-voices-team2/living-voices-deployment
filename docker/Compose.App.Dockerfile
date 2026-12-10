FROM eclipse-temurin:21-jdk AS builder

WORKDIR /src

COPY gradle ./gradle
COPY gradlew build.gradle settings.gradle ./
COPY src ./src

RUN sed -i '/^networkTimeout=/d' gradle/wrapper/gradle-wrapper.properties
RUN echo 'networkTimeout=120000' >> gradle/wrapper/gradle-wrapper.properties

RUN bash gradlew --no-daemon --max-workers=2 bootJar

RUN set -eu; \
    set -- $(find build/libs -maxdepth 1 -name '*.jar' ! -name '*-plain.jar'); \
    test "$#" -eq 1; \
    cp "$1" /tmp/app.jar

FROM eclipse-temurin:21-jre

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /tmp/app.jar /app/app.jar

USER 10001

ENTRYPOINT ["java", "-jar", "/app/app.jar"]
