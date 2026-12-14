<template>
  <div
    class="offcanvas offcanvas-sidebar offcanvas-start d-md-none"
    tabindex="-1"
    id="menuSideLeft"
    aria-labelledby="menuSideLeftLabel"
  >
    <div class="offcanvas-header">
      <h5 id="menuSideLeftLabel">
        Menu
      </h5>
      <button
        type="button"
        class="btn-close"
        data-bs-dismiss="offcanvas"
        aria-label="Fechar"
      />
    </div>
    <div class="offcanvas-body">
      <ul class="nav flex-column">
        <li
          class="nav-item"
          v-for="link in linksAtivos"
          :key="link.texto"
        >
          <a
            v-if="link.link"
            :href="link.link"
            class="nav-link"
          >
            <b-img
              v-if="link.image"
              :src="link.image"
              fluid
              rounded="0"
              class=""
            />
            <FontAwesomeIcon
              v-else-if="link.icon"
              :icon="link.icon"
              class=""
            />
            <span class="sidebar-label">{{ link.texto }}</span>
          </a>
          <router-link
            v-else-if="link.route"
            :to="{ name: link.route }"
            class="nav-link"
            @click="closeOffCanvas('#menuSideLeft')"
          >
            <b-img
              v-if="link.image"
              :src="link.image"
              fluid
              rounded="0"
              class=""
            />
            <FontAwesomeIcon
              v-else-if="link.icon"
              :icon="link.icon"
              class=""
            />
            <span>{{ link.texto }}</span>
          </router-link>
        </li>
      </ul>
    </div>
  </div>
  <div
    ref="sidebar"
    class="sidebar d-none d-md-flex flex-column collapsed"
  >
    <ul class="nav flex-column">
      <li
        ref="toggleSidebar"
        class="nav-item"
      >
        <span class="toggle-btn">☰</span>
      </li>
      <li
        class="nav-item"
        v-for="link in linksAtivos"
        :key="link.texto"
      >
        <a
          v-if="link.link"
          :href="link.link"
          class="nav-link"
        >
          <b-img
            v-if="link.image"
            :src="link.image"
            fluid
            rounded="0"
            class=""
          />
          <FontAwesomeIcon
            v-else-if="link.icon"
            :icon="link.icon"
            class=""
          />
          <span class="sidebar-label">{{ link.texto }}</span>
        </a>
        <router-link
          v-else-if="link.route"
          :to="{ name: link.route }"
          class="nav-link"
        >
          <b-img
            v-if="link.image"
            :src="link.image"
            fluid
            rounded="0"
            class=""
          />
          <FontAwesomeIcon
            v-else-if="link.icon"
            :icon="link.icon"
            class=""
          />
          <span class="sidebar-label">{{ link.texto }}</span>
        </router-link>
      </li>
      <!-- Outras opções -->
    </ul>
  </div>
</template>

<script setup>
// 1. Imports
import { onMounted, ref, computed } from 'vue'
import * as bootstrap from 'bootstrap'
import { useAuthStore } from '~@/stores/AuthStore'
// 2. Composables
const authStore = useAuthStore()

// 3. Props & Emits

// 4. State & Refs
const sidebar = ref(null)
const toggleSidebar = ref(null)
const links = ref([
  {
    icon: 'home',
    route: 'app_vue_v6',
    texto: 'Início'
  },
  {
    image: '/static/imgs/icon_mesa_diretora.png',
    route: '',
    texto: 'Mesa Diretora'
  },
  {
    image: '/static/imgs/icon_comissoes.png',
    route: '',
    texto: 'Comissões'
  },
  {
    image: '/static/imgs/icon_parlamentares.png',
    route: '',
    texto: 'Parlamentares'
  },
  {
    image: '/static/imgs/icon_pautas.png',
    route: '',
    texto: 'Pautas'
  },
  {
    image: import.meta.env.PROD ? '/static/v6/imgs/icon_plenarias.png' : '/static/imgs/icon_plenarias.png',
    route: 'sessao_plenaria_list_link',
    texto: 'Sessões Plenárias'
  },
  {
    image: '/static/imgs/icon_materia_legislativa.png',
    route: '',
    texto: 'Matérias Legislativas'
  },
  {
    image: '/static/imgs/icon_normas_juridicas.png',
    route: '',
    texto: 'Normas Jurídicas'
  },
  {
    image: '/static/imgs/icon_relatorios.png',
    route: '',
    texto: 'Relatórios'
  },
  {
    icon: 'columns',
    route: '',
    link: '/v6/painelsetadmin',
    texto: 'Eventos e Painéis'
  },
  {
    icon: 'hat-wizard',
    route: 'chat_module_view',
    texto: 'LegisBee'
  }
])
// o menu do perfil `isolado`: a raiz do servidor leva cada um para onde ele trabalha
const LINKS_DO_ISOLADO = [
  {
    icon: 'home',
    link: '/',
    texto: 'Início'
  },
  {
    icon: 'file-pdf',
    route: 'draft_manage',
    texto: 'Draft'
  }
]

// 5. Computed Properties
const linksAtivos = computed(() => {
  if (!authStore.temPortal) return LINKS_DO_ISOLADO
  return links.value.filter(link => link.route !== '' || link.link !== '')
})

// 6. Watchers

// 7. Events & Lifecycle Hooks
onMounted(() => {
  toggleSidebar.value.addEventListener('click', () => {
    sidebar.value.classList.toggle('collapsed')
  })
})

// 8. Functions
const closeOffCanvas = (selector) => {
    const offcanvasElement = document.getElementById(selector.replace('#', ''))
    const offcanvasInstance = bootstrap.Offcanvas.getOrCreateInstance(offcanvasElement)
    offcanvasInstance.hide()
}
</script>

<style lang="scss">
  .sidebar {
    position: fixed;
    top: var(--header-height);
    transition: all 0.2s;
    bottom: 0;
    z-index: 2;

    background-color: var(--cmj-sideleft-bg);
    &:hover {
      border-right: 1px solid var(--bs-border-color-translucent);
      background-color: var(--cmj-sideleft-bg-hover);
    }

    .toggle-btn {
      cursor: pointer;
      padding: 1em 1.5em;
      display: block;
      text-align: left;

      &:hover {
        background-color: var(--nav-bg-hover-color);
      }
    }
  }

  .sidebar, .offcanvas-sidebar {

    .nav-item {
      text-align: center;
    }

    .nav-link {
      margin: 0;
      padding: 0;
      display: flex;
      align-items: center;
      justify-content: flex-start;
      height: 2.5em;
      white-space: nowrap;

      img {
        padding: 0.8em;
        width: var(--width-sidebar-collapsed);
      }

      svg {
        width: var(--width-sidebar-collapsed);
      }

      &:hover {
        background-color: var(--nav-bg-hover-color);
      }
    }

    &.collapsed {
      width: var(--width-sidebar-collapsed);
      .sidebar-label {
        font-size: 0em;
      }
    }

    .sidebar-label {
      transition: all 0.2s;
      font-size: 1em;
      padding-right: 1em;
    }
  }

  .offcanvas-sidebar {
    z-index: 10000;
    .offcanvas-body {
      padding: 0;
    }
    .nav-link {
      img {
        width: 2em;
        padding: 0;
      }
      svg {
        width: 2em;
      }
    }
  }
</style>
