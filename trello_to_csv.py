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


def normalize_json(data):
    if 'boards' in data and isinstance(data['boards'], list):
        boards = data['boards']
        all_lists = data.get('lists', [])
        all_cards = data.get('cards', [])
        all_labels = data.get('labels', [])
        all_members = data.get('members', [])
        all_checklists = data.get('checklists', [])

        if not all_lists and not all_cards:
            for board in boards:
                board_id = board.get('id')
                if 'lists' in board:
                    for lst in board['lists']:
                        lst.setdefault('idBoard', board_id)
                        all_lists.append(lst)
                if 'cards' in board:
                    for card in board['cards']:
                        card.setdefault('idBoard', board_id)
                        all_cards.append(card)
                if 'labels' in board:
                    for label in board['labels']:
                        label.setdefault('idBoard', board_id)
                        all_labels.append(label)
                if 'members' in board:
                    all_members.extend(board['members'])
                if 'checklists' in board:
                    all_checklists.extend(board['checklists'])

        return {
            'boards': boards,
            'lists': all_lists,
            'cards': all_cards,
            'labels': all_labels,
            'members': all_members,
            'checklists': all_checklists,
            'export_type': 'multi_board'
        }

    board_data = {
        'id': data.get('id', ''),
        'name': data.get('name', '未命名看板'),
        'desc': data.get('desc', ''),
        'closed': data.get('closed', False),
        'lists': data.get('lists', []),
        'cards': data.get('cards', []),
        'labels': data.get('labels', []),
        'members': data.get('members', []),
        'checklists': data.get('checklists', [])
    }
    return {
        'boards': [board_data],
        'lists': data.get('lists', []),
        'cards': data.get('cards', []),
        'labels': data.get('labels', []),
        'members': data.get('members', []),
        'checklists': data.get('checklists', []),
        'export_type': 'single_board'
    }


def parse_trello_data(data, exclude_archived=False):
    normalized = normalize_json(data)
    export_type = normalized['export_type']

    boards = {}
    for board in normalized['boards']:
        is_closed = board.get('closed', False)
        boards[board['id']] = {
            'id': board['id'],
            'name': board.get('name', '未命名看板'),
            'desc': board.get('desc', ''),
            'closed': is_closed
        }

    lists = {}
    for lst in normalized['lists']:
        lists[lst['id']] = {
            'id': lst['id'],
            'name': lst.get('name', '未命名列表'),
            'board_id': lst.get('idBoard', ''),
            'closed': lst.get('closed', False)
        }

    members = {}
    for member in normalized['members']:
        members[member['id']] = {
            'id': member['id'],
            'username': member.get('username', ''),
            'full_name': member.get('fullName', member.get('username', member.get('id', '')))
        }

    labels = {}
    for label in normalized['labels']:
        labels[label['id']] = {
            'id': label['id'],
            'name': label.get('name', ''),
            'color': label.get('color', '')
        }

    checklists_by_id = {}
    for cl in normalized['checklists']:
        items = []
        for item in cl.get('checkItems', []):
            items.append({
                'id': item.get('id', ''),
                'name': item.get('name', ''),
                'state': item.get('state', 'incomplete'),
                'due': item.get('due')
            })
        checklists_by_id[cl['id']] = {
            'id': cl['id'],
            'name': cl.get('name', 'Checklist'),
            'idCard': cl.get('idCard', ''),
            'items': items
        }

    cards = []
    for card in normalized['cards']:
        board_id = card.get('idBoard', '')
        list_id = card.get('idList', '')

        if board_id and board_id not in boards:
            boards[board_id] = {
                'id': board_id,
                'name': card.get('boardName', f'看板({board_id[:8]})'),
                'desc': '',
                'closed': False
            }

        if list_id and list_id not in lists:
            lists[list_id] = {
                'id': list_id,
                'name': card.get('listName', f'列表({list_id[:8]})'),
                'board_id': board_id,
                'closed': False
            }

        card_checklists = []

        card_cl_ids = card.get('idChecklists', [])
        if card_cl_ids:
            for cl_id in card_cl_ids:
                if cl_id in checklists_by_id:
                    card_checklists.append(checklists_by_id[cl_id])
        elif 'checklists' in card and isinstance(card['checklists'], list):
            for cl in card['checklists']:
                items = []
                for item in cl.get('checkItems', []):
                    items.append({
                        'id': item.get('id', ''),
                        'name': item.get('name', ''),
                        'state': item.get('state', 'incomplete'),
                        'due': item.get('due')
                    })
                card_checklists.append({
                    'id': cl.get('id', ''),
                    'name': cl.get('name', 'Checklist'),
                    'idCard': card['id'],
                    'items': items
                })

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

        last_activity = card.get('dateLastActivity')
        if last_activity:
            try:
                dt = datetime.fromisoformat(last_activity.replace('Z', '+00:00'))
                last_activity = dt.strftime('%Y-%m-%d %H:%M:%S')
            except (ValueError, AttributeError):
                pass

        is_card_closed = card.get('closed', False)
        is_list_closed = lists.get(list_id, {}).get('closed', False)
        is_board_closed = boards.get(board_id, {}).get('closed', False)

        cards.append({
            'id': card['id'],
            'name': card.get('name', '未命名卡片'),
            'desc': card.get('desc', ''),
            'board_id': board_id,
            'board_name': boards.get(board_id, {}).get('name', ''),
            'list_id': list_id,
            'list_name': lists.get(list_id, {}).get('name', ''),
            'labels': '; '.join(card_labels),
            'members': '; '.join(card_members),
            'member_ids': card.get('idMembers', []),
            'due_date': due_date if due_date else '',
            'complete': card.get('dueComplete', False),
            'url': card.get('url', ''),
            'short_url': card.get('shortUrl', ''),
            'checklists': card_checklists,
            'check_items_count': sum(len(cl['items']) for cl in card_checklists),
            'check_items_done': sum(
                1 for cl in card_checklists
                for item in cl['items']
                if item['state'] == 'complete'
            ),
            'last_activity': last_activity,
            'comments_count': _count_badge(card, 'comments'),
            'attachments_count': _count_badge(card, 'attachments'),
            'card_closed': is_card_closed,
            'list_closed': is_list_closed,
            'board_closed': is_board_closed
        })

    return {
        'boards': boards,
        'lists': lists,
        'members': members,
        'labels': labels,
        'cards': cards,
        'export_type': export_type,
        'checklists_by_id': checklists_by_id
    }


def _count_badge(card, key):
    badges = card.get('badges', {})
    if isinstance(badges, dict):
        val = badges.get(key, 0)
        if isinstance(val, list):
            return len(val)
        if isinstance(val, int):
            return val
    return 0


def apply_archived_filter(parsed_data, exclude_archived):
    if not exclude_archived:
        return parsed_data['cards']

    return [
        c for c in parsed_data['cards']
        if not c['card_closed'] and not c['list_closed'] and not c['board_closed']
    ]


def filter_cards(parsed_data, cards, board_name=None, list_name=None):
    boards = parsed_data['boards']
    lists = parsed_data['lists']

    filter_info = {
        'board_filter': board_name,
        'list_filter': list_name,
        'board_matched': None,
        'list_matched': None,
        'available_boards': [b['name'] for b in boards.values()],
        'available_lists': list(set(l['name'] for l in lists.values())),
        'no_board_match': False,
        'no_list_match': False
    }

    if board_name:
        board_ids = [
            bid for bid, b in boards.items()
            if board_name.lower() in b['name'].lower()
        ]
        matched_names = [boards[bid]['name'] for bid in board_ids]
        filter_info['board_matched'] = matched_names
        if not board_ids:
            filter_info['no_board_match'] = True
            return [], filter_info
        else:
            cards = [c for c in cards if c['board_id'] in board_ids]

    if list_name:
        matched_cards = [
            c for c in cards
            if list_name.lower() in c['list_name'].lower()
        ]
        matched_list_names = list(set(c['list_name'] for c in matched_cards))
        filter_info['list_matched'] = matched_list_names
        if not matched_cards:
            filter_info['no_list_match'] = True
            return [], filter_info
        else:
            cards = matched_cards

    return cards, filter_info


def export_cards_csv(cards, output_path):
    fieldnames = [
        '看板名称', '看板已归档', '列表名称', '列表已归档', '卡片标题', '卡片已归档',
        '描述', '标签', '成员', '到期日', '到期是否完成',
        '清单项总数', '已完成清单项', '最后活动时间',
        '评论数', '附件数', '卡片链接'
    ]

    try:
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for card in cards:
                writer.writerow({
                    '看板名称': card['board_name'],
                    '看板已归档': '是' if card['board_closed'] else '否',
                    '列表名称': card['list_name'],
                    '列表已归档': '是' if card['list_closed'] else '否',
                    '卡片标题': card['name'],
                    '卡片已归档': '是' if card['card_closed'] else '否',
                    '描述': card['desc'],
                    '标签': card['labels'],
                    '成员': card['members'],
                    '到期日': card['due_date'],
                    '到期是否完成': '是' if card['complete'] else '否',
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
        'by_list': defaultdict(int),
        'archived_count': 0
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
            if card['card_closed'] or card['list_closed'] or card['board_closed']:
                stats[member_name]['archived_count'] += 1

    member_ids_with_cards = set()
    for card in cards:
        member_ids_with_cards.update(card['member_ids'])

    for member_id, member_info in all_members.items():
        if member_id not in member_ids_with_cards:
            stats[member_info['full_name']]['total'] = 0

    return stats


def print_report(parsed_data, cards, member_stats, filter_info, exclude_archived):
    print("\n" + "=" * 70)
    print("TRELLO 数据导出报告")
    print("=" * 70)

    export_type = parsed_data['export_type']
    print(f"导出格式: {'单看板导出' if export_type == 'single_board' else '多看板汇总导出'}")
    if exclude_archived:
        print("归档过滤: 已排除归档内容 (看板/列表/卡片)")
    else:
        print("归档过滤: 包含所有归档内容")

    print("-" * 70)

    if filter_info.get('board_filter'):
        if filter_info['no_board_match']:
            print(f"⚠ 过滤条件 - 看板名称包含: '{filter_info['board_filter']}'")
            print(f"  未找到匹配的看板！当前数据中可用的看板:")
            for name in sorted(filter_info['available_boards']):
                print(f"    - {name}")
        else:
            print(f"过滤条件 - 看板名称包含: '{filter_info['board_filter']}'")
            print(f"  匹配到的看板: {', '.join(filter_info['board_matched'])}")

    if filter_info.get('list_filter'):
        if filter_info['no_list_match']:
            print(f"⚠ 过滤条件 - 列表名称包含: '{filter_info['list_filter']}'")
            print(f"  未找到匹配的列表！当前数据中可用的列表:")
            for name in sorted(filter_info['available_lists']):
                print(f"    - {name}")
        else:
            print(f"过滤条件 - 列表名称包含: '{filter_info['list_filter']}'")
            print(f"  匹配到的列表: {', '.join(filter_info['list_matched'])}")

    print("-" * 70)

    boards = parsed_data['boards']
    lists = parsed_data['lists']
    members = parsed_data['members']
    labels = parsed_data['labels']

    total_boards = len(boards)
    archived_boards = sum(1 for b in boards.values() if b['closed'])
    print(f"看板总数: {total_boards}" + (f" (其中归档: {archived_boards})" if archived_boards > 0 else ""))

    total_lists = len(lists)
    archived_lists = sum(1 for l in lists.values() if l['closed'])
    print(f"列表总数: {total_lists}" + (f" (其中归档: {archived_lists})" if archived_lists > 0 else ""))

    print(f"成员总数: {len(members)}")
    print(f"标签总数: {len(labels)}")

    total_cards = len(cards)
    archived_cards = sum(1 for c in cards if c['card_closed'] or c['list_closed'] or c['board_closed'])
    print(f"导出卡片数: {total_cards}" + (f" (其中归档: {archived_cards})" if archived_cards > 0 else ""))

    total_check_items = sum(c['check_items_count'] for c in cards)
    completed_check_items = sum(c['check_items_done'] for c in cards)
    print(f"清单项总数: {total_check_items}")
    if total_check_items > 0:
        print(f"清单项完成率: {completed_check_items / total_check_items * 100:.1f}%")

    print("\n" + "-" * 70)
    print("按看板统计")
    print("-" * 70)
    board_stats = defaultdict(lambda: {'total': 0, 'archived': 0})
    for card in cards:
        board_stats[card['board_name']]['total'] += 1
        if card['board_closed']:
            board_stats[card['board_name']]['archived'] += 1
    for board_name, stats in sorted(board_stats.items(), key=lambda x: -x[1]['total']):
        line = f"  {board_name}: {stats['total']} 张卡片"
        if stats['archived'] > 0:
            line += f" (归档: {stats['archived']})"
        print(line)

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
            if data['archived_count'] > 0:
                print(f"    涉及归档卡片: {data['archived_count']}")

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
        description='Trello JSON备份文件转CSV工具 (支持单看板/多看板导出格式)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  python trello_to_csv.py trello_backup.json
  python trello_to_csv.py trello_backup.json --board "项目A"
  python trello_to_csv.py trello_backup.json --list "待办"
  python trello_to_csv.py trello_backup.json --board "项目A" --list "进行中"
  python trello_to_csv.py trello_backup.json --exclude-archived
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
        '--exclude-archived',
        action='store_true',
        help='排除归档的看板、列表和卡片 (默认包含所有)'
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
    parsed_data = parse_trello_data(data, exclude_archived=False)

    export_type_label = '单看板' if parsed_data['export_type'] == 'single_board' else '多看板'
    print(f"检测到导出格式: {export_type_label}")
    print(f"解析完成: {len(parsed_data['boards'])} 个看板, {len(parsed_data['cards'])} 张卡片, {len(parsed_data['checklists_by_id'])} 个清单")

    print("正在应用过滤条件 ...")
    cards = apply_archived_filter(parsed_data, args.exclude_archived)
    if args.exclude_archived:
        print(f"排除归档后: {len(cards)} 张卡片")

    cards, filter_info = filter_cards(parsed_data, cards, args.board, args.list)

    if filter_info.get('no_board_match') or filter_info.get('no_list_match'):
        print("警告: 过滤条件未能匹配到任何数据")

    if not cards:
        print("警告: 没有找到任何卡片")
        if not args.no_report:
            print_report(parsed_data, [], {}, filter_info, args.exclude_archived)
        sys.exit(0)

    print(f"过滤后剩余: {len(cards)} 张卡片")

    cards_csv = f"{args.output_prefix}_cards.csv"
    checklists_csv = f"{args.output_prefix}_checklists.csv"

    print("正在导出CSV文件 ...")
    export_cards_csv(cards, cards_csv)
    export_checklists_csv(cards, checklists_csv)

    if not args.no_report:
        print("正在生成统计报告 ...")
        member_stats = calculate_member_stats(cards, parsed_data['members'])
        print_report(parsed_data, cards, member_stats, filter_info, args.exclude_archived)

    print("完成!")


if __name__ == '__main__':
    main()
