<template>
  <div :class="['root-layout', !headerVisible ? 'no-header' : '', !sideLeftVisible ? 'no-sideleft' : '', !siderightVisible || !$slots.sideright ? 'no-sideright' : '']">
    <header v-if="headerVisible">
      <div class="header-left d-md-none">
        <slot name="header-left" />
      </div>

      <div class="header-main">
        <div class="brand">
          <slot name="brand" />
        </div>
        <div class="header-detail">
          <slot name="header-detail" />
        </div>
      </div>

      <div class="header-right">
        <slot name="header-right" />
      </div>
    </header>

    <aside
      class="sideleft"
      v-if="sideLeftVisible"
    >
      <slot name="sideleft" />
    </aside>

    <main class="main">
      <slot name="main" />
    </main>

    <div
      class="sideright"
      v-if="siderightVisible && $slots.sideright"
    >
      <slot name="sideright" />
    </div>
  </div>
</template>

<script setup>
// 1. Imports
import { onMounted, inject, ref } from 'vue'

const EventBus = inject('EventBus')

const sideLeftVisible = ref(true)
const siderightVisible = ref(true)
const headerVisible = ref(true)

EventBus.on('side:toggle-sideleft', () => {
  sideLeftVisible.value = !sideLeftVisible.value
})
EventBus.on('side:close-sideleft', () => {
  sideLeftVisible.value = false
})

EventBus.on('side:toggle-sideright', () => {
  siderightVisible.value = !siderightVisible.value
})
EventBus.on('side:close-sideright', () => {
  siderightVisible.value = false
})

EventBus.on('side:toggle-header', () => {
  headerVisible.value = !headerVisible.value
})
EventBus.on('side:close-header', () => {
  headerVisible.value = false
})

// 2. Composables

// 3. Props & Emits

// 4. State & Refs

// 5. Computed Properties

// 6. Watchers

// 7. Events & Lifecycle Hooks
onMounted(() => {
  document.addEventListener('wheel', handleDisableAutoRolagem, { passive: true })
  document.addEventListener('touchmove', handleDisableAutoRolagem, { passive: true })
})
const handleDisableAutoRolagem = (event) => {
  // EventBus.emit('disable-auto-rolagem')
}

// 8. Functions
</script>

<style lang="scss">
.root-layout {
  top: 0;
  right: 0;
  left: 0;

  font-size: 1rem;
  line-height: 1;

  display: grid;

  grid-template-areas:
    "header header header"
    "sideleft main sideright";
  grid-template-rows: auto 1fr;
  grid-template-columns: var(--width-sidebar-collapsed) 1fr var(--width-sideright);

  &.no-header {
    grid-template-areas:
      "sideleft main sideright";
    grid-template-rows: 1fr;
  }
  &.no-sideleft {
    grid-template-areas:
      "header header header"
      "main main sideright";
    grid-template-columns: 0 1fr var(--width-sideright);
  }
  &.no-sideright {
    grid-template-areas:
      "header header header"
      "sideleft main main";
    grid-template-columns: var(--width-sidebar-collapsed) 1fr 0;
  }
  &.no-sideleft.no-sideright {
    grid-template-areas:
      "header header header"
      "main main main";
    grid-template-columns: 0 1fr 0;
  }

  header {
    grid-area: header;
    display: flex;
    align-items: center;
    position: fixed;
    left: 0;
    right: 0;
    justify-content: space-between;
    background-color: var(--cmj-header-background-color);
    z-index: 10000;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
    a, button {
      color: var(--bs-light);
      text-decoration: none;
    }
    .header-left {
      width: 2.4em;
      height: var(--header-height);
      z-index: 1;
    }
    .header-right {
      width: var(--header-height);
      height: var(--header-height);
      z-index: 1;
    }
    .header-left {
      height: 100%;
      button {
        width: 100%;
        height: 100%;
        border: 0;
        background: none;
        &:hover {
          background-color: var(--bs-body-bg);
        }
      }
    }
    .header-main {
      color: var(--bs-light);
      flex-grow: 2;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;

      .btn {
        padding-top: 0;
        padding-bottom: 0;
        line-height: 1;
      }
      .header-detail {
        display: flex;
        justify-content: flex-end;
        gap: 0.5em;
        height: 100%;
        margin-top: -0.5em;
        //padding-right: 0.5em;
        .accessibility {
          .btn {
            padding: 0 0.7em;
          }
        }
      }
    }
  }

  main {
    grid-area: main;
    // background-color: #eee;
    margin-top: var(--header-height);
    min-height: calc(100vh - var(--header-height));
    background-color: var(--cmj-main-bg);
  }

  aside {
    grid-area: sideleft;
    position: relative;
  }

  .sideright {
    grid-area: sideright;
    position: relative;
    margin-top: var(--header-height);
    min-height: calc(100vh - var(--header-height));
  }
}

@media screen and (min-width: 480px) {
  .root-layout {
    header {
      .header-main {
        flex-direction: row;
        align-items: center;
        justify-content: space-between;
        .btn {
          line-height: 1.5;
        }
        .header-detail {
          margin-top: 0;
        }
      }
    }
  }
}

@media screen and (min-width: 768px) {

}
</style>
