import Login from '../views/Login.vue'
import Home from '../views/mobile/Home.vue'
import MobileLayout from '../layouts/MobileLayout.vue'

const Chat = () => import('../views/Chat.vue')
const Knowledge = () => import('../views/mobile/Knowledge.vue')
const MyFeedback = () => import('../views/MyFeedback.vue')

const routes = [
  { path: '/login', name: 'mobile-login', component: Login },
  {
    path: '/',
    component: MobileLayout,
    redirect: '/home',
    children: [
      { path: 'home', name: 'mobile-home', component: Home, meta: { title: '首页' } },
      { path: 'chat', name: 'mobile-chat', component: Chat, meta: { title: '问答' } },
      {
        path: 'knowledge',
        name: 'mobile-knowledge',
        component: Knowledge,
        meta: { title: '知识库' }
      },
      {
        path: 'feedback',
        name: 'mobile-feedback',
        component: MyFeedback,
        meta: { title: '我的反馈' }
      }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/home' }
]

export default routes
