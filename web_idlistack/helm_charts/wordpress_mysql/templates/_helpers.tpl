{{/*
Return chart name
*/}}
{{- define "wordpress.name" -}}
{{- .Chart.Name -}}
{{- end }}

{{/*
Return full release name
*/}}
{{- define "wordpress.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end }}

{{/*
Common labels
*/}}
{{- define "wordpress.labels" -}}
app.kubernetes.io/name: {{ include "wordpress.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}
