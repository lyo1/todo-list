<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  modelValue: string | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string | null]
}>()

const presets = [
  '#F87171',
  '#FB923C',
  '#FBBF24',
  '#A3E635',
  '#34D399',
  '#22D3EE',
  '#60A5FA',
  '#A78BFA',
  '#F472B6',
  '#94A3B8',
]

const isCustom = computed(
  () => !!props.modelValue && !presets.includes(props.modelValue),
)
const customValue = computed(() => props.modelValue ?? '#60A5FA')

function select(color: string | null) {
  emit('update:modelValue', color)
}

function onCustom(e: Event) {
  emit('update:modelValue', (e.target as HTMLInputElement).value.toUpperCase())
}
</script>

<template>
  <div class="color-picker">
    <button
      type="button"
      class="swatch swatch-default"
      :class="{ active: !modelValue }"
      title="默认（不设颜色）"
      @click="select(null)"
    />
    <button
      v-for="color in presets"
      :key="color"
      type="button"
      class="swatch"
      :class="{ active: modelValue === color }"
      :style="{ background: color }"
      :title="color"
      @click="select(color)"
    />
    <label class="swatch swatch-custom" :class="{ active: isCustom }" title="自定义颜色">
      <input type="color" :value="customValue" @input="onCustom" />
      <span class="custom-dot" :style="{ background: isCustom ? customValue : 'conic-gradient(#f87171, #fbbf24, #34d399, #60a5fa, #a78bfa, #f87171)' }" />
    </label>
  </div>
</template>

<style scoped>
.color-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  align-items: center;
}
.swatch {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 2px solid transparent;
  padding: 0;
  cursor: pointer;
  box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.08) inset;
  transition: transform 0.12s, box-shadow 0.12s;
  position: relative;
}
.swatch:hover {
  transform: scale(1.12);
}
.swatch.active {
  border-color: #fff;
  box-shadow: 0 0 0 2px #4a90d9;
}
.swatch-default {
  background: #fff linear-gradient(
    135deg,
    transparent 45%,
    #e5484d 45%,
    #e5484d 55%,
    transparent 55%
  );
}
.swatch-custom {
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  overflow: hidden;
}
.swatch-custom input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
  width: 100%;
  height: 100%;
  border: none;
  padding: 0;
}
.custom-dot {
  width: 100%;
  height: 100%;
  border-radius: 50%;
}
</style>
