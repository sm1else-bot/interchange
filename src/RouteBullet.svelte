<script>
  /** @type {{route: Pick<import('./subway-map.js').Route, 'bullet' | 'express_bullet' | 'color' | 'text_color'>}} */
  let { route } = $props();
</script>

<span
  class="route-bullet"
  class:express={route.express_bullet}
  class:wide={route.bullet.length > 1}
  style:--route-color={route.color}
  style:--route-text={route.text_color}
  aria-hidden="true"
>{route.bullet}</span>
