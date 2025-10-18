#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
CSV转Excel工具
将爬取到的CSV文件转换为Excel格式，便于查看和分析

功能：
1. 读取所有CSV文件
2. 转换为Excel格式
3. 保持中文字符正确显示
4. 自动调整列宽

作者：你快乐就好
"""

import pandas as pd
import os
from openpyxl import Workbook
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.styles import Font, Alignment
import glob

def csv_to_excel():
    """将CSV文件转换为Excel格式"""
    
    # 查找所有CSV文件
    csv_files = glob.glob("*_results.csv")
    
    if not csv_files:
        print("未找到任何CSV文件！")
        return
    
    print(f"找到 {len(csv_files)} 个CSV文件:")
    for file in csv_files:
        print(f"  - {file}")
    
    # 创建Excel工作簿
    wb = Workbook()
    
    # 删除默认工作表
    wb.remove(wb.active)
    
    # 处理每个CSV文件
    for csv_file in csv_files:
        try:
            print(f"\n正在处理: {csv_file}")
            
            # 读取CSV文件
            df = pd.read_csv(csv_file, encoding='utf-8-sig')
            
            # 生成工作表名称（去掉文件扩展名和_results）
            sheet_name = csv_file.replace('_results.csv', '').replace('_最终版', '').replace('_完整翻页', '')
            # 限制工作表名称长度（Excel限制31个字符）
            if len(sheet_name) > 31:
                sheet_name = sheet_name[:31]
            
            # 创建工作表
            ws = wb.create_sheet(title=sheet_name)
            
            # 将DataFrame写入工作表
            for r in dataframe_to_rows(df, index=False, header=True):
                ws.append(r)
            
            # 设置样式
            # 设置标题行样式
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal='center', vertical='center')
            
            # 自动调整列宽
            for column in ws.columns:
                max_length = 0
                column_letter = column[0].column_letter
                
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                
                # 设置列宽，最小10，最大50
                adjusted_width = min(max(max_length + 2, 10), 50)
                ws.column_dimensions[column_letter].width = adjusted_width
            
            # 设置所有单元格居中对齐
            for row in ws.iter_rows():
                for cell in row:
                    cell.alignment = Alignment(horizontal='center', vertical='center')
            
            print(f"  ✓ 成功转换，共 {len(df)} 行数据")
            
        except Exception as e:
            print(f"  ✗ 处理 {csv_file} 时出错: {e}")
            continue
    
    # 保存Excel文件
    excel_filename = "国家社科基金项目数据汇总.xlsx"
    wb.save(excel_filename)
    
    print(f"\n🎉 转换完成！")
    print(f"Excel文件已保存为: {excel_filename}")
    print(f"共包含 {len(wb.worksheets)} 个工作表")

def create_summary_sheet():
    """创建汇总工作表"""
    
    # 查找所有CSV文件
    csv_files = glob.glob("*_results.csv")
    
    if not csv_files:
        return
    
    # 创建汇总数据
    summary_data = []
    
    for csv_file in csv_files:
        try:
            df = pd.read_csv(csv_file, encoding='utf-8-sig')
            
            # 提取关键词名称
            keyword = csv_file.replace('_results.csv', '').replace('_最终版', '').replace('_完整翻页', '')
            
            # 统计信息
            total_projects = len(df)
            
            # 按项目类别统计
            category_stats = df['项目类别'].value_counts().to_dict() if '项目类别' in df.columns else {}
            
            # 按年份统计（如果有立项时间列）
            year_stats = {}
            if '立项时间' in df.columns:
                years = df['立项时间'].dropna()
                if not years.empty:
                    year_counts = years.value_counts().to_dict()
                    year_stats = {str(k): v for k, v in year_counts.items() if str(k).isdigit()}
            
            summary_data.append({
                '关键词': keyword,
                '总项目数': total_projects,
                '重大项目': category_stats.get('重大项目', 0),
                '一般项目': category_stats.get('一般项目', 0),
                '重点项目': category_stats.get('重点项目', 0),
                '青年项目': category_stats.get('青年项目', 0),
                '后期资助项目': category_stats.get('后期资助项目', 0),
                '其他项目': total_projects - sum(category_stats.values())
            })
            
        except Exception as e:
            print(f"处理 {csv_file} 汇总信息时出错: {e}")
            continue
    
    if summary_data:
        # 创建汇总DataFrame
        summary_df = pd.DataFrame(summary_data)
        
        # 保存汇总CSV
        summary_df.to_csv("数据汇总统计.csv", index=False, encoding='utf-8-sig')
        print(f"✓ 汇总统计已保存为: 数据汇总统计.csv")
        
        return summary_df
    
    return None

if __name__ == "__main__":
    print("=" * 50)
    print("CSV转Excel工具")
    print("=" * 50)
    
    # 转换CSV到Excel
    csv_to_excel()
    
    # 创建汇总统计
    print("\n正在创建汇总统计...")
    summary_df = create_summary_sheet()
    
    if summary_df is not None:
        print("\n📊 数据汇总:")
        print(summary_df.to_string(index=False))
    
    print("\n✨ 所有转换完成！")
