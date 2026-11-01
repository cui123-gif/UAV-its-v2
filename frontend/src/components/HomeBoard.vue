<template>
  <div>
    <div class="stat-grid">
      <div v-for="c in data.cards" :key="c.label" class="stat-card" :class="c.type">
        <div class="label">{{ c.label }}</div>
        <div class="value">{{ c.value }}</div>
        <div class="hint">{{ c.hint }}</div>
      </div>
    </div>

    <el-card v-for="t in data.tables" :key="t.title" style="margin-top:14px" shadow="never">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:650">{{ t.title }}</span>
          <el-button v-if="t.link" link type="primary" @click="$router.push(t.link)">进入 ›</el-button>
        </div>
      </template>
      <el-table :data="t.rows" size="small" empty-text="">
        <el-table-column v-for="col in t.columns" :key="col.prop"
                         :prop="col.prop" :label="col.label" />
        <template #empty>
          <div class="muted" style="padding:14px 0">{{ t.empty_text || '暂无数据' }}</div>
        </template>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
defineProps({ data: { type: Object, default: () => ({ cards: [], tables: [] }) } })
</script>
