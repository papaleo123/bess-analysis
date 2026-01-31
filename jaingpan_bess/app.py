import streamlit as st
import numpy as np
import numpy_financial as npf
import pandas as pd
import plotly.express as px

# ==========================================
# 1. 核心计算引擎 (已更新成本逻辑)
# ==========================================
class StorageProject:
    def __init__(self, 
                 unit_capex,          # 单瓦时造价
                 daily_cycles,        # 日循环次数
                 price_spread,        # 峰谷价差
                 total_opex_per_wh,   # 【新增】综合年运营成本 (含税/运维/分成等)
                 capacity_mwh=100,    # 装机容量
                 project_years=15,    # 项目年限
                 degradation_year1=0.04,
                 degradation_after=0.025,
                 residual_rate=0.03
                 ):
        self.unit_capex = unit_capex
        self.daily_cycles = daily_cycles
        self.price_spread = price_spread
        self.total_opex_per_wh = total_opex_per_wh # 接收综合成本
        self.capacity_wh = capacity_mwh * 1000 * 1000
        self.project_years = project_years
        self.deg_y1 = degradation_year1
        self.deg_after = degradation_after
        self.residual_rate = residual_rate
        self.rte = 0.88 
        self.dod = 0.90 

    def calculate_cashflow(self):
        investment = self.capacity_wh * self.unit_capex
        cash_flows = [-investment]
        current_capacity_factor = 1.0
        
        details = []

        for year in range(1, self.project_years + 1):
            # 物理计算
            effective_capacity_wh = self.capacity_wh * current_capacity_factor
            annual_discharge_kwh = (effective_capacity_wh * self.dod * self.daily_cycles * 330) / 1000
            
            # 财务计算
            revenue = annual_discharge_kwh * self.price_spread
            
            # 【核心修改】：使用综合成本计算总支出
            # 综合支出 = 装机容量 * 单瓦综合成本
            total_cost = self.capacity_wh * self.total_opex_per_wh
            
            net_cash = revenue - total_cost
            
            if year == self.project_years:
                net_cash += investment * self.residual_rate
            
            cash_flows.append(net_cash)
            details.append({
                "年份": year,
                "有效容量(%)": round(current_capacity_factor * 100, 2),
                "年收入(万元)": round(revenue / 10000, 2),
                "综合支出(万元)": round(total_cost / 10000, 2), # 显示为综合支出
                "净现金流(万元)": round(net_cash / 10000, 2)
            })

            decay = self.deg_y1 if year == 1 else self.deg_after
            current_capacity_factor -= decay
            
        return cash_flows, pd.DataFrame(details)

    def get_metrics(self):
        cf, df_details = self.calculate_cashflow()
        try:
            irr = npf.irr(cf)
        except:
            irr = 0
            
        cumsum = np.cumsum(cf)
        try:
            payback_idx = np.where(cumsum > 0)[0][0]
            payback = (payback_idx - 1) + abs(cumsum[payback_idx-1]) / cf[payback_idx]
        except:
            payback = 99
            
        return irr, payback, df_details

# ==========================================
# 2. Streamlit Web 界面
# ==========================================

st.set_page_config(page_title="储能收益分析(简化版)", layout="wide")

st.title("🔋 工商业储能收益率分析模型")
st.markdown("---")

# --- 侧边栏 ---
st.sidebar.header("1. 基础参数")
fixed_capacity = st.sidebar.number_input("装机容量 (MWh)", value=100)
project_years = st.sidebar.number_input("项目年限 (年)", value=15)

st.sidebar.markdown("---")
st.sidebar.header("2. 成本与衰减")
# 【新增】综合成本输入框
st.sidebar.info("💡 提示：将运维、保险、税收、业主分成打包估算。")
base_opex = st.sidebar.number_input(
    "👉 年综合运营支出 (元/Wh/年)", 
    value=0.04, 
    step=0.01, 
    format="%.2f",
    help="例如：0.04 代表每瓦每年支出 4分钱 用于覆盖运维、保险、税费和分成。"
)

deg_y1 = st.sidebar.number_input("首年衰减率 (%)", value=4.0) / 100
deg_after = st.sidebar.number_input("以后年衰减率 (%)", value=2.5) / 100

st.sidebar.markdown("---")
st.sidebar.header("3. 基准模型设定")
base_capex = st.sidebar.number_input("基准造价 (元/Wh)", value=1.2, step=0.05)
base_cycles = st.sidebar.number_input("基准日循环 (次)", value=2.0, step=0.1)
base_spread = st.sidebar.number_input("基准价差 (元/kWh)", value=0.7, step=0.05)

# --- 主逻辑 ---

# 实例化基准模型
base_model = StorageProject(base_capex, base_cycles, base_spread, base_opex, 
                            fixed_capacity, project_years, deg_y1, deg_after)
base_irr, base_payback, base_df = base_model.get_metrics()

# 结果展示
col1, col2, col3, col4 = st.columns(4)
col1.metric("全投资 IRR", f"{base_irr:.2%}", delta_color="normal")
col2.metric("静态回收期", f"{base_payback:.2f} 年")
col3.metric("首年总收入", f"{base_df.iloc[0]['年收入(万元)']} 万")
col4.metric("首年总支出", f"{base_df.iloc[0]['综合支出(万元)']} 万", help="含运维、税、保险、分成等")

st.markdown("---")

# 选项卡
tab1, tab2, tab3, tab4 = st.tabs(["💰 造价敏感性", "⚡ 循环敏感性", "📈 价差敏感性", "📋 详细数据"])

# Tab 1: 造价
with tab1:
    st.caption(f"当前固定条件：价差 {base_spread} 元, 循环 {base_cycles} 次, 综合支出 {base_opex} 元/Wh/年")
    capex_range = np.arange(0.8, 1.85, 0.05)
    res_capex = []
    for c in capex_range:
        m = StorageProject(c, base_cycles, base_spread, base_opex, fixed_capacity, project_years, deg_y1, deg_after)
        i, p, _ = m.get_metrics()
        res_capex.append({"造价(元/Wh)": round(c, 2), "IRR": round(i*100, 2)})
    
    fig1 = px.line(pd.DataFrame(res_capex), x="造价(元/Wh)", y="IRR", markers=True, title="IRR 随造价变化")
    fig1.add_vline(x=base_capex, line_dash="dash")
    st.plotly_chart(fig1, use_container_width=True)

# Tab 2: 循环
with tab2:
    st.caption(f"当前固定条件：造价 {base_capex} 元, 价差 {base_spread} 元, 综合支出 {base_opex} 元/Wh/年")
    cycle_range = np.arange(1.0, 3.1, 0.1)
    res_cycle = []
    for c in cycle_range:
        m = StorageProject(base_capex, c, base_spread, base_opex, fixed_capacity, project_years, deg_y1, deg_after)
        i, p, _ = m.get_metrics()
        res_cycle.append({"日循环次数": round(c, 1), "IRR": round(i*100, 2)})
    
    fig2 = px.line(pd.DataFrame(res_cycle), x="日循环次数", y="IRR", markers=True, title="IRR 随循环次数变化")
    fig2.add_vline(x=base_cycles, line_dash="dash")
    st.plotly_chart(fig2, use_container_width=True)

# Tab 3: 价差
with tab3:
    st.caption(f"当前固定条件：造价 {base_capex} 元, 循环 {base_cycles} 次, 综合支出 {base_opex} 元/Wh/年")
    spread_range = np.arange(0.4, 1.25, 0.05)
    res_spread = []
    for s in spread_range:
        m = StorageProject(base_capex, base_cycles, s, base_opex, fixed_capacity, project_years, deg_y1, deg_after)
        i, p, _ = m.get_metrics()
        res_spread.append({"价差(元/kWh)": round(s, 2), "IRR": round(i*100, 2)})
        
    fig3 = px.line(pd.DataFrame(res_spread), x="价差(元/kWh)", y="IRR", markers=True, title="IRR 随价差变化")
    fig3.add_vline(x=base_spread, line_dash="dash")
    st.plotly_chart(fig3, use_container_width=True)

# Tab 4: 数据表
with tab4:
    st.subheader("现金流测算明细")
    st.dataframe(base_df, use_container_width=True)