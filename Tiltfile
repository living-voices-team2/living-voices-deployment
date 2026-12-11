allow_k8s_contexts('living-voices')

apps = [
    'recording-service',
    'transcription-service',
    'dictionary-service',
    'notification-service',
    'edge-service'
]
for app in apps:
    repo = '../' + app
    custom_build(
        app,
        'bash scripts/build-image.sh ' + app,
        deps=[repo + '/src', repo + '/build.gradle', repo + '/settings.gradle',
              repo + '/gradlew', repo + '/gradle', 'scripts/build-image.sh', 'docker/App.Dockerfile'],
        outputs_image_ref_to='.tilt/' + app + '.ref',
        disable_push=True,
    )

k8s_yaml(kustomize('kubernetes/environments/development'))
k8s_resource('keycloak', port_forwards=['8080:8080'])
k8s_resource('rabbitmq', port_forwards=['15672:15672'])
for app in apps:
    dependencies = ['keycloak', 'redis'] if app == 'edge-service' else ['postgres', 'keycloak', 'rabbitmq']
    k8s_resource(app, resource_deps=dependencies, port_forwards=['9000:9000'] if app == 'edge-service' else [])
