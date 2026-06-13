#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime


def load_json(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"错误: 找不到文件 {file_path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"错误: JSON解析失败 - {e}")
        sys.exit(1)
    except Exception as e:
        print(f"错误: 读取文件失败 - {e}")
        sys.exit(1)


def parse_trello_data(data):
    boards = {}
    lists = {}
    members = {}
    labels = {}
    cards = []

    for board in data.get('boards', []):
        if not board.get('closed', False):
            boards[board['id']] = {
                'id': board['id'],
                'name': board['name'],
                'desc': board.get('desc', '')
            }

    for lst in data.get('lists', []):
        if not lst.get('closed', False):
            lists[lst['id']] = {
                'id': lst['id'],
                'name': lst['name'],
                'board_id': lst['idBoard']
            }

    for member in data.get('members', []):
        members[member['id']] = {
            'id': member['id'],
            'username': member.get('username', ''),
            'full_name': member.get('fullName', member.get('username', ''))
        }

    for label in data.get('labels', []):
        labels[label['id']] = {
            'id': label['id'],
            'name': label.get('name', ''),
            'color': label.get('color', '')
        }

    for card in data.get('cards', []):
        if card.get('closed', False):
            continue

        board_id = card.get('idBoard')
        list_id = card.get('idList')

        if board_id not in boards:
            continue

        card_labels = []
        for label_id in card.get('idLabels', []):
            if label_id in labels:
                label_name = labels[label_id]['name']
                if label_name:
                    card_labels.append(label_name)

        card_members = []
        for member_id in card.get('idMembers', []):
            if member_id in members:
                card_members.append(members[member_id]['full_name'])

        due_date = card.get('due')
        if due_date:
            try:
                dt = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
                due_date = dt.strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, AttributeError):
                pass

        checklists_data = []
        for checklist in card.get('checklists', []):
            checklist_items = []
            for item in checklist.get('checkItems', []):
                checklist_items.append({
                    'id': item['id'],
                    'name': item['name'],
                    'state': item.get('state', 'incomplete'),
                    'due': item.get('due')
                })
            checklists_data.append({
                'id': checklist['id'],
                'name': checklist.get('name', 'Checklist'),
                'items': checklist_items
            })

        last_activity = card.get('dateLastActivity')
        if last_activity:
            try:
                dt = datetime.fromisoformat(last_activity.replace('Z', '+00:00'))
                last_activity = dt.strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, AttributeError):
                pass

        cards.append({
            'id': card['id'],
            'name': card['name'],
            'desc': card.get('desc', ''),
            'board_id': board_id,
            'board_name': boards[board_id]['name'] if board_id in boards else '',
            'list_id': list_id,
            'list_name': lists[list_id]['name'] if list_id in lists else '',
            'labels': '; '.join(card_labels),
            'members': '; '.join(card_members),
            'member_ids': card.get('idMembers', []),
            'due_date': due_date if due_date else '',
            'complete': card.get('dueComplete', False),
            'url': card.get('url', ''),
            'short_url': card.get('shortUrl', ''),
            'checklists': checklists_data,
            'check_items_count': sum(len(cl['items']) for cl in checklists_data),
            'check_items_done': sum(
                1 for cl in checklists_data
                for item in cl['items']
                if item['state'] == 'complete'
            ),
            'last_activity': last_activity,
            'comments_count': len(card.get('badges', {}).get('comments', [])),
            'attachments_count': len(card.get('badges', {}).get('attachments', []))
        })

    return {
        'boards': boards,
        'lists': lists,
        'members': members,
        'labels': labels,
        'cards': cards
    }


def filter_cards(parsed_data, board_name=None, list_name=None):
    cards = parsed_data['cards']
    boards = parsed_data['boards']

    if board_name:
        board_ids = [
            bid for bid, b in boards.items()
            if board_name.lower() in b['name'].lower()
        ]
        if not board_ids:
            print(f"警告: 没有找到名称包含 '{board_name}' 的看板")
            return []
        cards = [c for c in cards if c['board_id'] in board_ids]

    if list_name:
        cards = [
            c for c in cards
            if list_name.lower() in c['list_name'].lower()
        ]

    return cards


def export_cards_csv(cards, output_path):
    fieldnames = [
        '看板名称', '列表名称', '卡片标题', '描述', '标签', '成员',
        '到期日', '是否完成', '清单项总数', '已完成清单项', '最后活动时间',
        '评论数', '附件数', '卡片链接'
    ]

    try:
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for card in cards:
                writer.writerow({
                    '看板名称': card['board_name'],
                    '列表名称': card['list_name'],
                    '卡片标题': card['name'],
                    '描述': card['desc'],
                    '标签': card['labels'],
                    '成员': card['members'],
                    '到期日': card['due_date'],
                    '是否完成': '是' if card['complete'] else '否',
                    '清单项总数': card['check_items_count'],
                    '已完成清单项': card['check_items_done'],
                    '最后活动时间': card['last_activity'],
                    '评论数': card['comments_count'],
                    '附件数': card['attachments_count'],
                    '卡片链接': card['url']
                })
        print(f"卡片清单已导出到: {output_path}")
    except Exception as e:
        print(f"错误: 导出卡片CSV失败 - {e}")
        sys.exit(1)


def export_checklists_csv(cards, output_path):
    fieldnames = [
        '看板名称', '列表名称', '卡片标题', '清单名称',
        '清单项名称', '状态', '到期日'
    ]

    try:
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for card in cards:
                for checklist in card['checklists']:
                    for item in checklist['items']:
                        due_date = item.get('due', '')
                        if due_date:
                            try:
                                dt = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
                                due_date = dt.strftime('%Y-%m-%d %H:%M:%S')
                            except (ValueError, AttributeError):
                                pass

                        writer.writerow({
                            '看板名称': card['board_name'],
                            '列表名称': card['list_name'],
                            '卡片标题': card['name'],
                            '清单名称': checklist['name'],
                            '清单项名称': item['name'],
                            '状态': '已完成' if item['state'] == 'complete' else '未完成',
                            '到期日': due_date
                        })
        print(f"清单项已导出到: {output_path}")
    except Exception as e:
        print(f"错误: 导出清单项CSV失败 - {e}")
        sys.exit(1)


def calculate_member_stats(cards, all_members):
    stats = defaultdict(lambda: {
        'total': 0,
        'completed': 0,
        'checklist_items': 0,
        'checklist_completed': 0,
        'by_list': defaultdict(int)
    })

    for card in cards:
        for member_id in card['member_ids']:
            member_name = all_members.get(member_id, {}).get('full_name', member_id)
            stats[member_name]['total'] += 1
            stats[member_name]['checklist_items'] += card['check_items_count']
            stats[member_name]['checklist_completed'] += card['check_items_done']
            stats[member_name]['by_list'][card['list_name']] += 1
            if card['complete']:
                stats[member_name]['completed'] += 1

    member_ids_with_cards = set()
    for card in cards:
        member_ids_with_cards.update(card['member_ids'])

    for member_id, member_info in all_members.items():
        if member_id not in member_ids_with_cards:
            stats[member_info['full_name']]['total'] = 0

    return stats


def print_report(parsed_data, cards, member_stats, filters):
    print("\n" + "=" * 70)
    print("TRELLO 数据导出报告")
    print("=" * 70)

    if filters.get('board'):
        print(f"过滤条件 - 看板名称包含: {filters['board']}")
    if filters.get('list'):
        print(f"过滤条件 - 列表名称包含: {filters['list']}")
    print("-" * 70)

    print(f"看板总数: {len(parsed_data['boards'])}")
    print(f"列表总数: {len(parsed_data['lists'])}")
    print(f"成员总数: {len(parsed_data['members'])}")
    print(f"标签总数: {len(parsed_data['labels'])}")
    print(f"导出卡片数: {len(cards)}")

    total_check_items = sum(c['check_items_count'] for c in cards)
    completed_check_items = sum(c['check_items_done'] for c in cards)
    print(f"清单项总数: {total_check_items}")
    if total_check_items > 0:
        print(f"清单项完成率: {completed_check_items / total_check_items * 100:.1f}%")

    print("\n" + "-" * 70)
    print("按看板统计")
    print("-" * 70)
    board_stats = defaultdict(int)
    for card in cards:
        board_stats[card['board_name']] += 1
    for board_name, count in sorted(board_stats.items(), key=lambda x: -x[1]):
        print(f"  {board_name}: {count} 张卡片")

    print("\n" + "-" * 70)
    print("按列表统计")
    print("-" * 70)
    list_stats = defaultdict(int)
    for card in cards:
        list_stats[(card['board_name'], card['list_name'])] += 1
    for (board_name, list_name), count in sorted(list_stats.items(), key=lambda x: (-x[1], x[0][0], x[0][1])):
        print(f"  [{board_name}] {list_name}: {count} 张卡片")

    print("\n" + "-" * 70)
    print("成员统计")
    print("-" * 70)

    if member_stats:
        sorted_members = sorted(
            member_stats.items(),
            key=lambda x: (-x[1]['total'], x[0])
        )

        for member_name, data in sorted_members:
            total = data['total']
            completed = data['completed']
            completion_rate = (completed / total * 100) if total > 0 else 0

            check_total = data['checklist_items']
            check_done = data['checklist_completed']
            check_rate = (check_done / check_total * 100) if check_total > 0 else 0

            print(f"\n  {member_name}")
            print(f"    卡片总数: {total}")
            print(f"    已完成卡片: {completed}")
            print(f"    卡片完成率: {completion_rate:.1f}%")
            print(f"    清单项总数: {check_total}")
            print(f"    清单项完成率: {check_rate:.1f}%")

            if data['by_list']:
                print(f"    按列表分布:")
                for list_name, count in sorted(data['by_list'].items(), key=lambda x: -x[1]):
                    print(f"      - {list_name}: {count} 张")
    else:
        print("  暂无成员统计数据")

    print("\n" + "=" * 70)
    print("报告生成完毕")
    print("=" * 70 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description='Trello JSON备份文件转CSV工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  python trello_to_csv.py trello_backup.json
  python trello_to_csv.py trello_backup.json --board "项目A"
  python trello_to_csv.py trello_backup.json --list "待办"
  python trello_to_csv.py trello_backup.json --board "项目A" --list "进行中"
  python trello_to_csv.py trello_backup.json -o my_output
        '''
    )

    parser.add_argument(
        'json_file',
        help='Trello导出的JSON备份文件路径'
    )

    parser.add_argument(
        '--board', '-b',
        dest='board',
        help='只导出名称包含指定关键词的看板'
    )

    parser.add_argument(
        '--list', '-l',
        dest='list',
        help='只导出名称包含指定关键词的列表'
    )

    parser.add_argument(
        '--output', '-o',
        dest='output_prefix',
        default='trello_export',
        help='输出文件前缀 (默认: trello_export)'
    )

    parser.add_argument(
        '--no-report',
        action='store_true',
        help='不显示统计报告'
    )

    args = parser.parse_args()

    if not os.path.exists(args.json_file):
        print(f"错误: 文件不存在: {args.json_file}")
        sys.exit(1)

    print(f"正在读取: {args.json_file} ...")
    data = load_json(args.json_file)

    print("正在解析数据 ...")
    parsed_data = parse_trello_data(data)

    print(f"解析完成: {len(parsed_data['boards'])} 个看板, {len(parsed_data['cards'])} 张卡片")

    print("正在应用过滤条件 ...")
    filtered_cards = filter_cards(parsed_data, args.board, args.list)

    if not filtered_cards:
        print("警告: 过滤后没有找到任何卡片")
        if not args.no_report:
            print_report(parsed_data, [], {}, {'board': args.board, 'list': args.list})
        sys.exit(0)

    print(f"过滤后剩余: {len(filtered_cards)} 张卡片")

    cards_csv = f"{args.output_prefix}_cards.csv"
    checklists_csv = f"{args.output_prefix}_checklists.csv"

    print("正在导出CSV文件 ...")
    export_cards_csv(filtered_cards, cards_csv)
    export_checklists_csv(filtered_cards, checklists_csv)

    if not args.no_report:
        print("正在生成统计报告 ...")
        member_stats = calculate_member_stats(filtered_cards, parsed_data['members'])
        print_report(parsed_data, filtered_cards, member_stats, {'board': args.board, 'list': args.list})

    print("完成!")


if __name__ == '__main__':
    main()
