<template>
  <div class="mcp-container">
    <div>
      <div class="mcp-header">
        <h3 class="bold-title">{{ $t('functionDialog.sharedServices') }}</h3>
        <el-button class="shared-refresh" size="mini" icon="el-icon-refresh" :disabled="loading" @click="refresh">
          {{ $t('functionDialog.refresh') }}
        </el-button>
      </div>
      <div class="servers" :aria-label="$t('functionDialog.sharedServices')">
        <button v-for="key in servers" :key="key" type="button" :title="key" :aria-pressed="key === selected"
          :disabled="state === 'loadingServers' || state === 'failedServers'" @click="key !== selected && selectServer(key)">{{ key }}</button>
      </div>
    </div>
    <div class="shared-tools" aria-live="polite">
      <div class="mcp-header">
        <h3 class="bold-title">{{ $t('functionDialog.discoveredTools') }}</h3>
        <div v-if="selected && state === 'ready'" class="enabled-count">
          <el-checkbox :disabled="!tools.length" :value="tools.length > 0 && enabled === tools.length"
            :indeterminate="enabled > 0 && enabled < tools.length" @change="checked => toggle(tools, checked)">{{ $t('functionDialog.selectAll') }}</el-checkbox>
          <span>{{ $t('functionDialog.enabledCount', { enabled, total: tools.length }) }}</span>
        </div>
      </div>
      <div class="mcp-tools-list">
        <div v-if="loading" class="no-tools">{{ $t('functionDialog.loading') }}</div>
        <div v-else-if="state === 'failedServers' || state === 'failedTools'" class="no-tools">{{ $t('functionDialog.noToolsOrUnknown') }}</div>
        <div v-else-if="!servers.length" class="no-tools">{{ $t('functionDialog.noSharedServices') }}</div>
        <div v-else-if="!tools.length" class="no-tools">{{ $t('functionDialog.noSharedTools') }}</div>
        <div v-else class="tool-grid">
          <div v-for="name in tools" :key="name" class="tool-check-item" :title="name">
            <el-checkbox :value="!disabled.has(name)" @change="checked => toggle([name], checked)">{{ name }}</el-checkbox>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import Api from '@/apis/api';
import { normalizeSharedTools } from '@/utils/sharedMcpTools';

export default {
  props: { agentId: { type: String, required: true }, value: { type: Object, required: true } },
  data() {
    return { servers: [], selected: null, tools: [], state: 'idle', sequence: 0 };
  },
  computed: {
    loading() { return this.state === 'loadingServers' || this.state === 'loadingTools'; },
    disabled() { return new Set(this.value[this.selected] || []); },
    enabled() { return this.tools.filter(name => !this.disabled.has(name)).length; },
  },
  created() { this.refresh(); },
  beforeDestroy() { this.sequence++; },
  methods: {
    list(server) {
      return new Promise((resolve, reject) => Api.agent.getSharedMcpCatalog(this.agentId, server, ({ data }) => {
        const names = data?.data;
        if (data?.code === 0 && Array.isArray(names) && names.every(n => typeof n === 'string' && n.trim())) {
          resolve([...new Set(names)]);
        } else reject(new Error('Invalid shared MCP catalog'));
      }, reject));
    },
    async refresh() {
      if (this.loading) return;
      const seq = ++this.sequence;
      this.state = 'loadingServers';
      try {
        const keys = await this.list(null);
        if (seq !== this.sequence) return;
        this.servers = keys;
        await this.selectServer(keys.includes(this.selected) ? this.selected : (keys[0] || null));
      } catch {
        if (seq === this.sequence) this.state = 'failedServers';
      }
    },
    async selectServer(key) {
      const seq = ++this.sequence;
      this.selected = key;
      this.tools = [];
      if (key === null) { this.state = 'ready'; return; }
      this.state = 'loadingTools';
      try {
        const tools = await this.list(key);
        if (seq !== this.sequence) return;
        this.tools = tools;
        this.state = 'ready';
      } catch {
        if (seq === this.sequence) this.state = 'failedTools';
      }
    },
    toggle(names, checked) {
      if (this.state !== 'ready' || !this.selected) return;
      const disabled = new Set(this.disabled);
      for (const name of names) {
        if (checked) disabled.delete(name);
        else disabled.add(name);
      }
      const policy = Object.assign(Object.create(null), this.value);
      policy[this.selected] = [...disabled];
      this.$emit('input', normalizeSharedTools(policy));
    },
  },
};
</script>

<style lang="scss" scoped>
@import '../styles/mcp-tools-panel.scss';

.servers { max-height: 220px; overflow-y: auto; scrollbar-width: thin; }
.servers button {
  display: block; width: 100%; text-align: left; padding: 6px 8px; border: 0; background: transparent; cursor: pointer;
  font-size: 14px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.servers button[aria-pressed="true"] { background: #ecf5ff; color: #326daa; }
</style>
