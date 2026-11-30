/* gtklock colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
   Don't edit; the lock screen's style.css imports this file and uses the names. */
{% for name, value in palette -%}
@define-color {{ name }} {{ value }};
{% endfor -%}
{%- set a11y = a11y if a11y is defined else {"motion": "full", "contrast": "normal"} %}
{%- if lock is defined and lock.over %}

/* {{ meta.name }}'s own lock screen: its emblem kit's lock/over.png ({{ lock.over }}) comes over the
   burn-in after the screen locks, in CSS inside gtklock (nothing drives it from outside). */
#emblem-over {
  min-width: 560px; min-height: 560px;
  background-image: url("emblem/lock/over.png");
  background-size: 560px 560px; background-repeat: no-repeat; background-position: center;
{%- if a11y.motion == "full" %}
  opacity: 0;
  animation: over-creep {{ lock.seconds if lock.seconds is defined else 40 }}s ease-in 2s forwards;
{%- else %}
  opacity: {{ lock.opacity if lock.opacity is defined else 0.85 }};
{%- endif %}
}
{%- if a11y.motion == "full" %}
@keyframes over-creep { from { opacity: 0; } to { opacity: {{ lock.opacity if lock.opacity is defined else 0.85 }}; } }
{%- endif %}
{%- endif %}
