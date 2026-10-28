import { useState } from 'react';
import { Layout, Input, Button, Card, Tag, Drawer, Typography } from 'antd';
import { SendOutlined, PaperClipOutlined, BulbOutlined } from '@ant-design/icons';
import './App.css'; 

const { Header, Content, Sider } = Layout;

function App() {
  const [drawerVisible, setDrawerVisible] = useState(false);

  return (
    <Layout style={{ height: '100vh', padding: '20px', background: '#f0f2f5' }}>
      
      {/* 顶部导航 */}
      <Header style={{ background: '#fff', borderRadius: '8px', marginBottom: '20px', display: 'flex', alignItems: 'center' }}>
        <h2>织时 WeaveTime - 智能日程 Agent</h2>
      </Header>

      <Layout style={{ background: 'transparent', gap: '20px' }}>
        {/* 左侧：对话区 */}
        <Sider width="35%" style={{ background: '#fff', borderRadius: '8px', padding: '16px', display: 'flex', flexDirection: 'column' }}>
          <Typography.Title level={4}>💬 对话协商区</Typography.Title>
          <div style={{ flex: 1, overflowY: 'auto', marginBottom: '16px' }}>
            <div style={{ background: '#f0f0f0', padding: '10px', borderRadius: '8px', marginBottom: '10px' }}>[AI] 你好，我是织时。请告诉我你这周的安排。</div>
            <div style={{ background: '#e6f7ff', padding: '10px', borderRadius: '8px', marginBottom: '10px', textAlign: 'right' }}>[用户] 这周准备比赛，周五交AI报告...</div>
            <div style={{ background: '#f0f0f0', padding: '10px', borderRadius: '8px', marginBottom: '10px' }}>[AI] 报告预计需要多久？</div>
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <Input placeholder="输入你的需求..." size="large" />
            <Button type="primary" icon={<PaperClipOutlined />} size="large" />
            <Button type="primary" icon={<SendOutlined />} size="large" />
          </div>
        </Sider>

        {/* 右侧：日历区 */}
        <Content style={{ background: '#fff', borderRadius: '8px', padding: '16px', display: 'flex', flexDirection: 'column' }}>
          <Typography.Title level={4}>📅 周计划可视化区</Typography.Title>
          
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '10px', flex: 1 }}>
            {['周一', '周二', '周三', '周四', '周五'].map(day => (
              <Card size="small" title={day} key={day} style={{ background: '#fafafa' }}>
                {day === '周一' && (
                  <>
                    <Tag color="default" style={{ marginBottom: '8px', cursor: 'pointer' }} onClick={() => setDrawerVisible(true)}>硬约束: 上课</Tag>
                    <Tag color="blue" style={{ marginBottom: '8px', cursor: 'pointer' }} onClick={() => setDrawerVisible(true)}>任务: 写报告 (2h)</Tag>
                  </>
                )}
                {day === '周三' && (
                   <Tag color="default" style={{ marginBottom: '8px', cursor: 'pointer' }} onClick={() => setDrawerVisible(true)}>硬约束: 社团会议</Tag>
                )}
              </Card>
            ))}
          </div>
        </Content>
      </Layout>

      {/* 底部滑出的解释面板 */}
      <Drawer
        title={<span><BulbOutlined /> 为什么这样排？</span>}
        placement="bottom"
        height={200}
        onClose={() => setDrawerVisible(false)}
        open={drawerVisible}
      >
        <p><strong>排程理由：</strong> 因为【实验报告】截止周五（硬约束），预估 4h。系统将其拆分并安排在周一、周二下午。</p >
        <p><strong>依据来源：</strong> <a href=" ">《实验指导书》</a > | <a href="#">你的课程表</a ></p >
      </Drawer>
    </Layout>
  );
}

export default App;