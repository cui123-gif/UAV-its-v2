<template>
  <div style="height:100%;display:grid;place-items:center">
    <el-result icon="warning" title="403 无访问权限"
               sub-title="当前角色没有访问该模块的权限，请使用有权限的账号登录或联系系统管理员。">
      <template #extra>
        <el-button type="primary" @click="$router.push('/home')">返回我的工作台</el-button>
      </template>
    </el-result>
  </div>
</template>
