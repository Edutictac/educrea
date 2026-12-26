<script setup lang="ts">
import AppIcon from '../components/AppIcon.vue'
import GuideText from '../components/GuideText.vue'
import GuideVideo from '../components/GuideVideo.vue'
import { guideSections, shotUrl } from '../i18n/guide'
import { guideText, guideUi } from '../i18n/guideUi'
import { locale } from '../i18n'
</script>

<template>
  <div class="manual">
    <header class="manual-head">
      <h1>{{ guideText(guideUi.title, locale) }}</h1>
      <p>{{ guideText(guideUi.lead, locale) }}</p>
      <RouterLink class="button" to="/projects?nuevo=1"><AppIcon name="plus" :size="18" />{{ guideText(guideUi.start, locale) }}</RouterLink>
    </header>
    <div class="manual-layout">
      <nav class="manual-toc" aria-labelledby="manual-contents">
        <h2 id="manual-contents">{{ guideText(guideUi.contents, locale) }}</h2>
        <ul><li v-for="section in guideSections" :key="section.id"><RouterLink :to="`#${section.id}`">{{ guideText(section.title, locale) }}</RouterLink></li></ul>
      </nav>
      <div class="manual-body">
        <section v-for="section in guideSections" :id="section.id" :key="section.id" :aria-labelledby="`${section.id}-title`">
          <h2 :id="`${section.id}-title`"><AppIcon :name="section.icon" :size="22" />{{ guideText(section.title, locale) }}</h2>
          <template v-for="(block, index) in section.blocks" :key="index">
            <p v-if="block.type === 'p'"><GuideText :text="block.text" /></p>
            <p v-else-if="block.type === 'tip' || block.type === 'warn'" class="notice" :class="{ ok: block.type === 'tip' }">
              <strong>{{ guideText(guideUi[block.type], locale) }}:</strong> <GuideText :text="block.text" /></p>
            <ol v-else-if="block.type === 'steps'" class="manual-steps"><li v-for="(item, i) in block.items" :key="i"><GuideText :text="item" /></li></ol>
            <ul v-else-if="block.type === 'list'"><li v-for="(item, i) in block.items" :key="i"><GuideText :text="item" /></li></ul>
            <div v-else-if="block.type === 'table'" class="manual-table" tabindex="0" role="region" :aria-labelledby="`${section.id}-title`"><table>
              <thead><tr><th v-for="(cell, i) in block.head" :key="i" scope="col">{{ guideText(cell, locale) }}</th></tr></thead>
              <tbody><tr v-for="(row, r) in block.rows" :key="r"><template v-for="(cell, i) in row" :key="i">
                <th v-if="i === 0" scope="row"><GuideText :text="cell" /></th><td v-else><GuideText :text="cell" /></td></template></tr></tbody>
            </table></div>
            <img v-else-if="block.type === 'shot'" :src="shotUrl(block.name, locale)" :alt="guideText(block.alt, locale)" width="1280" height="800" loading="lazy" />
            <GuideVideo v-else-if="block.type === 'video'" :name="block.name" :title="guideText(section.title, locale)" />
            <template v-else-if="block.type === 'qa'"><details v-for="(item, i) in block.items" :key="i">
              <summary>{{ guideText(item.q, locale) }}</summary><p><GuideText :text="item.a" /></p></details></template>
          </template>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.manual-head { max-width: 46rem; margin-bottom: 2rem; }
.manual-head p { font-size: 1.08rem; }
.manual-layout { display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 3rem; align-items: start; }
.manual-toc { position: sticky; top: 1rem; max-height: calc(100vh - 2rem); overflow: auto; }
.manual-toc h2 { font-size: 1rem; margin: 0 0 .5rem; }
.manual-toc ul { list-style: none; margin: 0; padding: 0; }
.manual-toc a { display: block; padding: .4rem 0; line-height: 1.35; }
.manual-body { max-width: 46rem; line-height: 1.65; }
.manual-body section { scroll-margin-top: 1rem; padding-bottom: 1.6rem; margin-bottom: 1.8rem; border-bottom: 1px solid var(--c-line); }
.manual-body section:last-child { border-bottom: 0; }
.manual-body h2 { display: flex; gap: .6rem; align-items: center; margin-top: 0; }
.manual-body li { margin: .45rem 0; }
.manual-steps { list-style: none; counter-reset: step; padding: 0; }
.manual-steps li { counter-increment: step; position: relative; padding-left: 2.6rem; margin: .8rem 0; }
.manual-steps li::before { content: counter(step); position: absolute; left: 0; top: 0; width: 1.75rem; height: 1.75rem; border-radius: 50%; background: var(--c-brand); color: #fff; font-weight: 700; font-size: .9rem; display: grid; place-items: center; }
.manual-body img { display: block; width: 100%; height: auto; margin: 1.2rem 0; border: 1px solid var(--c-line-2); border-radius: var(--radius); }
.manual-table { overflow-x: auto; }
.manual-table table { min-width: 34rem; }
.manual-table th, .manual-table td { text-align: left; vertical-align: top; padding: .6rem .7rem; border-bottom: 1px solid var(--c-line); }
.manual-body details { border-bottom: 1px solid var(--c-line); padding: .4rem 0; }
@media (max-width: 900px) {
  .manual-layout { grid-template-columns: minmax(0, 1fr); gap: 1.5rem; }
  .manual-toc { position: static; max-height: none; border: 1px solid var(--c-line); border-radius: var(--radius); padding: 1rem; background: var(--c-surface); }
}
</style>
