// $dbt — "database translate": resolve a user-facing string that originates
// from the backend database to the active locale, falling back to the original
// DB value when no override exists.
//
// Usage in templates:  {{ $dbt('model', row.id, row.modelName) }}
// Usage in scripts:     this.$dbt('param', row.paramCode, row.remark)
//
// Contract:
//   namespace  one of: 'model' | 'provider' | 'field' | 'dict' | 'param'
//   key        the STABLE technical identifier for the row (see dbOverrides.js)
//   fallback   the raw DB value to show when there is no override
//
// It reads i18n.locale so Vue re-renders reactively on language change (the
// same reactive dependency $t relies on). For the base locale (zh_CN) or any
// locale/namespace/key without an entry, it returns the fallback unchanged —
// so this never hides or corrupts data, it only localizes when a translation
// is present.

import i18n from '@/i18n';
import overrides from '@/i18n/dbOverrides';

export function dbt(namespace, key, fallback) {
  const locale = i18n.locale; // reactive dependency — re-renders on switch
  if (key == null) return fallback;
  const localeMap = overrides[locale];
  if (!localeMap) return fallback;
  const nsMap = localeMap[namespace];
  if (!nsMap) return fallback;
  const value = nsMap[String(key)];
  return value != null ? value : fallback;
}

export default {
  install(Vue) {
    Vue.prototype.$dbt = dbt;
  },
};
