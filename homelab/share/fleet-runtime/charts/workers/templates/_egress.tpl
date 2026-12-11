{{- define "fleet-workers.egress.check" -}}
{{- $e := .Values.egress -}}
{{- if not (has $e.mode (list "observe" "enforce")) }}{{ fail "egress.mode must be observe or enforce" }}{{ end }}
{{- if not (regexMatch "^[^[:space:]@]+@sha256:[a-f0-9]{64}$" ($e.image | default "")) }}{{ fail "egress.image needs a SHA256 digest" }}{{ end }}
{{- if not (regexMatch "^fleet-[a-z0-9-]+$" ($e.controlNamespace | default "")) }}{{ fail "egress.controlNamespace must name the fleet's control-plane namespace" }}{{ end }}
{{- if not $e.shellLabel }}{{ fail "egress.shellLabel is required" }}{{ end }}
{{- end -}}

{{- /* The public internet: everything but the private ranges and the blocked addresses. */ -}}
{{- define "fleet-workers.egress.internet" -}}
- ipBlock:
    cidr: 0.0.0.0/0
    except:
      {{- range .Values.egress.privateRanges }}
      - {{ . }}
      {{- end }}
      {{- range .Values.egress.blockedAddresses }}
      - {{ . }}/32
      {{- end }}
{{- end -}}

{{- define "fleet-workers.egress.dns" -}}
- to:
    - namespaceSelector:
        matchLabels: {kubernetes.io/metadata.name: {{ .Values.egress.dns.namespace }}}
      podSelector:
        matchLabels:
          {{- toYaml .Values.egress.dns.podLabels | nindent 10 }}
  ports:
    - {protocol: UDP, port: 53}
    - {protocol: TCP, port: 53}
{{- end -}}
