{{- /*
The session store's settings as JSON. Without a lead image the lead writer is
left out, even when the values still name one: its token file is mounted only
while the lead runs (services.yaml), and the store must not expect it.
*/}}
{{- define "fleet.sessionsJson" -}}
{{- $sessions := deepCopy .Values.sessionsConfig -}}
{{- if and (not .Values.images.lead) (kindIs "map" $sessions.writers) -}}
{{- $_ := set $sessions "writers" (omit $sessions.writers "lead") -}}
{{- end -}}
{{- $sessions | toJson -}}
{{- end -}}
