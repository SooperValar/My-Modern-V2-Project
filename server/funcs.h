/*************************************************************************

This file is part of 'Mercenaries of Astonia v2'
Copyright (c) 1997-2001 Daniel Brockhaus (joker@astonia.com)
All rights reserved.

**************************************************************************/

// -- server --
void xlog(char *format,...) __attribute__ ((format(printf,1,2)));
void seclog(char *format,...) __attribute__ ((format(printf,1,2)));
void chlog(int cn,char *format,...) __attribute__ ((format(printf,2,3)));
void plog(int nr,char *format,...) __attribute__ ((format(printf,2,3)));
void prof_tick(void);
unsigned long long prof_start(void);
void prof_stop(int task,unsigned long long cycle);
int csend(int nr,unsigned char *buf,int len);
void pkt_list(void);

// rdtsc
unsigned long long rdtsc(void);

// -- global --
void global_tick(void);

// -- populate --
void populate(void);
void pop_remove(void);
void init_lights(void);
int pop_create_bonus_belt(int cn);
int pop_create_char(int n,int drop);
void pop_wipe(void);
void pop_reset_all(void);
void xload(void);
int pop_create_item(int temp,int cn);
void pop_update(void);
void pop_skill(void);
void reset_changed_items(void);
void pop_save_all_chars(void);
void pop_save_char(int nr);
void pop_load_all_chars(void);

// -- tick --
void tick(void);
void player_exit(int nr);
void plr_logout(int cn,int nr,int reason);
void cl_list(void);

// -- disk --
void update(void);
void flush(void);
int load(void);
void unload(void);
void flush_char(int cn);

// -- plr --
void plr_map_set(int cn);
void plr_map_remove(int cn);
void plr_reset_status(int cn);

void player_exit(int nr);
void xsend(int nr,unsigned char *buf,int len);
void plr_act(int nr);
int ch_act_speed(int cn);
int ch_move_step(int cn);
int ch_cast_step(int cn);
int ch_attack_step(int cn,int melee);
int step_rate(int step,int frames);
int attack_steps(int cn);

// tier.c: item tiers for helmets and body armor
char *tier_name(int in);
int tier_create(int temp,int tier,int cat,int level);
int tier_upgrade(int in);
int tier_reroll(int in);
int tier_pick_template(int level,int helm);
void tier_kill_drop(int cn,int co);
void soul_kill_drop(int cn,int co);
int tier_chest_item(int temp);
int tier_font(int in);
void tier_tip_lines(int in,char *l1,char *l2);
int tier_tip_effect(int in,char lines[4][60]);
void item_marks(int in,unsigned char *letter,unsigned char *number);
int tier_effect_pct(int level,int lo,int hi);
void god_tier_item(int cn,char *a1,char *a2,char *a3,char *a4);
int tier_soulstone(int cn,int in,int in2);
int tier_make_soulstone(int level,int exp);
int tier_enemy_soulstone(int rank,int strong);
int tier_make_upstone(int level);
int use_soul_crucible(int cn,int in);
int use_upgrade_stone(int cn,int in);
void god_soul_level(int cn,char *a1,int up);
int tier_char_effect(int cn,int e);
void tier_regen(int cn,int standing,int moonmult,int nohp,int noend,int nomana);
int tier_ward(int co,int duration);
int tier_lasting(int cn,int duration);
int tier_enlightened(int cn,int p);
int tier_thorns(int cn);

// godshop.c
int godshop_cat(int co);
void godshop_fill(int cn,int co);
void godshop_take(int cn,int co,int nr);
void god_godshop(int cn,char *arg);
void god_note(int cn,char *text);
void god_setrecall(int cn,char *who,char *cx,char *cy);
int temple_in_lab(int cn);
int is_penta_enemy(int co);
void god_recall_default(int cn);
int tier_item_glow(int in);
int tier_tile_glow(int in,int cn);
void driver(int cn);
void driver_msg(int cn,int type,int dat1,int dat2,int dat3,int dat4);
int ch_base_status(int n);

// -- tick --
void char_play_sound(int cn,int nr,int vol,int pan);
void init_group(void);
int group_active(int cn);

// ---- act ----
int plr_check_target(int m);
void act_move_up(int cn);
void act_move_down(int cn);
void act_move_left(int cn);
void act_move_right(int cn);
void act_move_leftup(int cn);
void act_move_leftdown(int cn);
void act_move_rightup(int cn);
void act_move_rightdown(int cn);
void act_turn_up(int cn);
void act_turn_down(int cn);
void act_turn_left(int cn);
void act_turn_right(int cn);
void act_turn_leftup(int cn);
void act_turn_leftdown(int cn);
void act_turn_rightup(int cn);
void act_turn_rightdown(int cn);
void act_turn(int cn,int dir);
void act_attack(int cn);                // attack character in front of the character
void act_pickup(int cn);                // get the object in front of the character
void act_drop(int cn);          // drops the current object in front of the character
void act_use(int cn);
void act_give(int cn);
void act_bow(int cn);
void act_wave(int cn);
void act_skill(int cn);

int char_wears_item(int cn,int tmp);

// --- god ---
void god_init_freelist(void);
int god_create_item(int temp);
int god_create_char(int temp,int withitems);
int god_drop_item(int nr,int x,int y);
int god_drop_item_fuzzy(int nr,int x,int y);
int god_drop_item_destroy_target(int nr,int x,int y);
int god_give_char(int in,int cn);
int god_receive(int in,int cn);
char *day_end(int n);
void do_trash(int cn);
void do_trash_char(int cn,int n);
void do_spellup(int cn,char *name,char *pw);
void trash_return(int cn);
void trash_sweep(int cn);
int trash_item(int cn,int n);
void do_buffs(int cn);
int gc_mode(int cn);
void gc_set_mode(int cn,int mode);
int god_take_from_char(int in,int cn);
int god_drop_char(int cn,int x,int y);
int god_drop_char_fuzzy(int nr,int x,int y);
int god_drop_char_fuzzy_large(int nr,int x,int y,int xs,int ys);
int god_transfer_char(int cn,int x,int y);
int town_recall_dir(int x,int y);               // use_driver.c: the way to face at a town recall point (0: none)
void god_goto(int cn,int co,char *cx,char *cy);
void god_info(int cn,int co);
void god_who(int cn);
void god_top(int cn);
void god_create(int cn,int in);
void god_summon(int cn, char *spec1, char *spec2, char *spec3);
int god_thrall(int cn, char *spec1, char *spec2);
void god_mirror(int cn, char *spec1, char *spec2); //ML 7.11. ff
int god_remove_item(int cn,int nr);
void god_tavern(int cn);
void god_build(int cn,int x);
void god_build_cmd(int cn,char *arg);
int char_looktier(int cn);
void lab_save_temple(int cn);
int lab_restore_temple(int cn);
void lab_strip_items(int cn);
int use_lab11(int cn,int in);
void lab_glow_near(int cn);
void lab11_expire(int in);
void lab_left_check(int cn);
void char_apply_look(int cn);
void god_prestige(int cn,int co,char *arg);
void build_undo_begin(int cn);
void build_clear_cmd(int cn);
int build_clear_click(int cn,int x,int y);
void build_clear_reset(int cn);
void build_undo(int cn);
int repair_citem(int cn);
extern int sess_points[];
void god_set_flag(int cn,int co,unsigned long long flag);
void god_erase(int cn,int co,int insist);
int god_cmp_item2tmp(int in,int tmp);
int god_getitemtmp(int in);
void god_drdata(int cn,int co,int n,int val);
void god_destroy_items(int cn);
void god_raise_char(int cn,int co,int v);
void god_lower_char(int cn,int co,int v);
void god_donate_item(int in,int place);
void god_gold_char(int cn,int co,int v,char *silver);
void god_skill(int cn,int co,int n,int val);
void god_shrines(int cn,int co);
void god_luck(int cn,int co,int luck);
void user_who(int cn);
void god_set_purple(int cn,int co);
void god_iinfo(int cn,int in);
void god_tinfo(int cn,int temp);
void god_slap(int cn,int co);
void god_unique(int cn);
void god_reset_description(int cn,int co);
void god_set_name(int cn,int co,char *name);
void god_kick(int cn,int co);
void god_usurp(int cn,int co);
void god_grolm(int cn);
void god_gargoyle(int cn);
void god_grolm_info(int cn);
void god_grolm_start(int cn);
void god_racechange(int co,int temp);
void god_minor_racechange(int cn,int t);
char *int2str(int val);
void god_force(int cn, char *whom, char *text);
void do_enemy(int cn, char *npc, char *victim);
void god_exit_usurp(int cn);
void god_spritechange(int cn,int co,int sprite);
int god_is_banned(int addr);
void god_add_ban(int cn,int co);
void god_del_ban(int cn,int nr);
void god_list_ban(int cn);
void god_implist(int cn);
void god_set_gflag(int cn,int flag);
void god_init_badnames(void);
int god_is_badname(char *name);
int god_read_banlist(void);
void god_shutup(int cn,int co);

// ---- do ----
void do_log(int cn,int font,char *text);
void do_attack(int cn,int co,int surround);
int do_char_can_see(int cn,int co);
int do_char_can_see_item(int cn,int in);
void do_update_char(int cn);
void do_regenerate(int cn);
int do_lookup_char_self(char *name, int cn);
int do_lookup_char(char *name);
void console_poll(void);
void do_admin_log(int source, char *format,...);
void do_imp_log(int font,char *format,...);
void do_announce(int source, int author, char *format,...);

int do_raise_attrib(int cn,int nr);
int do_raise_skill(int cn,int nr);
int do_raise_hp(int cn);
int do_raise_end(int cn);
int do_raise_mana(int cn);
int do_lower_hp(int cn);
int do_lower_mana(int cn);

int attrib_needed(int v,int diff);
int hp_needed(int v,int diff);
int end_needed(int v,int diff);
int mana_needed(int v,int diff);
int skill_needed(int v,int diff);

void do_add_light(int x,int y,int stren);
// npctalk.c (MyV2 custom dialogue)
int talk_load(void);
int talk_entries(void);
int talk_custom_say(int cn,int co,char *text);
int talk_custom_give(int cn,int co,int in);
int quest_get(int co,int n);
void quest_set(int co,int n,int v);
void talk_set_echo(void (*f)(char *));
void talk_custom_kill(int cn,int co);
int talk_custom_near(int cn,int co);
int talk_chest_open(int cn,int in);
int tier_chest_reward(int tiers,int metals_mask,int piece,int lo,int hi);
int talk_has_near(int cn);
int talk_near_due(int cn,int co);
int talk_custom_money(int cn,int co,int money);
int talk_custom_use(int cn,int in);
int talk_test_use(int co,int x,int y);
void talk_journal(int cn);
int talk_test_kill(int co,int t,int *found);
int do_store_item(int cn);
int do_swap_item(int cn,int n);
void do_look_char(int cn,int co,int godflag,int autoflag,int lootflag);
void do_look_item(int cn,int in);
int do_char_calc_light(int cn,int light);
void do_char_log(int cn,int font,char *format,...) __attribute__ ((format(printf,3,4)));
void do_say(int cn,char *text);
int do_char_score(int cn);
void do_area_log(int cn,int co,int x,int y,int font,char *format,...) __attribute__ ((format(printf,6,7)));
int do_char_can_flee(int cn);
void remove_enemy(int cn);
void do_char_killed(int cn,int co);
void do_give(int cn,int co);
void do_area_sound(int cn,int co,int x,int y,int nr);
void do_notify_char(int cn,int type,int dat1,int dat2,int dat3,int dat4);
void do_area_notify(int cn,int co,int xs,int ys,int type,int dat1,int dat2,int dat3,int dat4);
void do_npc_shout(int cn,int type,int dat1,int dat2,int dat3,int dat4);
void do_shop_char(int cn,int co,int nr);
void do_give_exp(int cn,int p,int gflag,int rank);
int get_fight_skill(int cn);
int fight_skill_number(int cn);
int do_hurt(int cn,int co,int dam,int type);
void do_staff_log(int font,char *format,...) __attribute__ ((format(printf,2,3)));
int do_remove_unique(int cn);
void do_unique_info(int cn);
void do_look_depot(int cn,int co);
void do_depot_char(int cn,int co,int nr);
void do_sort(int cn,char *arg);
int do_depot_cost(int in);
void do_pay_depot(int cn);
int may_attack_msg(int cn,int co,int msg);
int do_maygive(int cn,int co,int in);
int do_item_value(int in);
void do_check_new_level(int cn);
int invis_level(int cn);
int dbatoi(char *text);
int dbatoi_self(int cn, char *text);
void do_seen(int cn, char *cco);
void do_spellignore(int cn);
int isgroup(int cn,int co);
void do_afk(int cn, char *msg);
void do_ransack_corpse(int cn, int co, char *msg);
void remember_pvp(int cn, int co);
void really_update_char(int cn);

//-- use --
void use_driver(int cn,int in,int worn);
void discord_feed(char kind,char *format,...);
void show_moon(int cn);
void herald_shout(int cn,char *message);
void do_rank(int cn);
void do_ranks(int cn);
int discord_feed_read(int since,void (*put)(int,char,char*));
void item_tick(void);
void map_tick(void);
void item_damage_armor(int cn,int dam);
void item_damage_weapon(int cn,int dam);
void item_damage_citem(int cn,int dam);
void item_damage_worn(int cn,int n,int dam);
int item_age(int in);
void step_driver_remove(int cn,int in);
int sub_door_driver(int cn,int in);
void finish_laby_teleport(int cn,int nr,int exp_pts);

//-- effect --
void effect_tick(void);
int fx_add_effect(int type,int duration,int d1,int d2,int d3);

// -- look --
void look_driver(int cn,int in);

//-- build --
void build_drop(int x,int y,int in);
void build_remove(int x,int y);
void pop_tick(void);

//-- helper --
void reset_go(int x,int y);
void remove_lights(int x,int y);
void add_lights(int x,int y);
int can_go(int x,int y,int tx,int ty);
int can_see(int cn,int x,int y,int tx,int ty,int maxdist);
int check_dlight(int x,int y);
void compute_dlight(int x,int y);
int char_id(int cn);
int gc_send(int cn,int co);
void do_gc_attack(int cn,char *arg);
void char_item_expire(int cn);
extern char *rank_name[];
extern char *who_rank_name[];
int rankdiff(int cn,int co);
int absrankdiff(int cn,int co);
int in_attackrange(int cn, int co);
int in_grouprange(int cn, int co);
int points2rank(int v);
int points_tolevel(int curr_exp);
int scale_exps(int cn,int co,int exps);
int scale_exps2(int cn,int co_rank,int exps);
int create_special_item(int temp);
int killed_class(int cn,int val);
const char *fk_name(int nr);
int fk_one(int nr);
int fk_killed(int cn,int val);
char *get_class_name(int nr);
void titlecase_str(char *str);
int prefix(char *name, char *abbr);
char *ago_string(int dt);
int use_labtransfer(int cn,int nr,int exp_pts);
void use_labtransfer2(int cn,int co);
void player_analyser(int cn,char *text);
void show_time(int cn);
void effectlist(int cn);
void init_badwords(void);
int is_badword(char *sentence);
int cap(int cn,int nr);
int use_soulstone(int cn,int in);
int load_mod(void);
void set_cap(int cn,int nr);

//-- skill_driver --
int spell_immunity(int power,int immun);
int friend_is_enemy(int cn,int cc);
void skill_driver(int cn,int nr);
void char_info(int cn,int co);
void item_info(int cn,int in,int look);
void spell_from_item(int cn,int in2);
void spell_from_drink(int cn,int in2,int drink);
int spell_boost(int cn,int co,int power);
int add_spell(int cn,int in);
void remove_spells(int cn);
int is_facing(int cn,int co);
int is_back(int cn,int co);
int spell_light(int cn,int co,int power);
int spell_protect(int cn,int co,int power);
int spell_enhance(int cn,int co,int power);
int spell_bless(int cn,int co,int power);
int spell_mshield(int cn,int co,int power);
int spell_heal(int cn,int co,int power);
int spell_curse(int cn,int co,int power);
int spell_stun(int cn,int co,int power);
int skill_lookup(char *skill);
int chance_base(int cn,int skill,int d20,int power);
int player_or_ghost(int cn,int co);

// -- driver --
int npc_driver_high(int cn);
void npc_driver_low(int cn);
int npc_msg(int cn,int type,int dat1,int dat2,int dat3,int dat4);
void update_shop(int cn);
int step_driver(int cn,int in);
int count_uniques(int cn);
int npc_add_enemy(int cn,int co,int allways);
int npc_is_enemy(int cn,int co);
int npc_list_enemies(int npc, int cn);
int npc_remove_enemy(int npc, int enemy);
void die_companion(int cn);
int is_potion(int in);
int is_scroll(int in);
int is_unique(int in);

// --- talk ---
void npc_hear(int cn,int co,char *text);
void strlower(char *str);

// --- area ---
char *get_area(int cn,int verbose);
char *get_area_m(int x,int y,int verbose);
char *get_area_street(int x,int y);
int zone_load(void);
int talk_quest_order(int t);
int quest_count(int co,int t);
int quest_reward_now(int t,int co,int *item,int *exp,int *gold,int *left,int *later);
int quest_teach(int t,int co);
int quest_skills(int t,int co,int *out);
void quest_text(int t,int co,const char *in,char *out,int max);
int quest_class_item(int t,int co,int item,int step);
int quest_has_class(int t);
int class_group(int co);
int quest_reward_limit(int t);
void quest_reward_at(int t,int cnt,int *item,int *exp,int *gold,int *stp);
int quest_item_count(int t,int stp);
int chain_giver(int n);
int chain_last(int n);
int chain_listed(int n);
int chain_order(int n);
const char *chain_name(int n);
int chain_rank(int n,int co,int *lo,int *hi);
int chain_step(int n,int co,int *items,int max,int *exp,int *lo,int *part,int *parts);
const char *chain_step_text(int n,int co);
int quest_reward_steps(int t);
int quest_gold_first(int t);
int talk_quest_trade(int cn,int co,int in,int t);
int talk_quest_maxed(int t,int co);
int quest_npc(int t);
int quest_is_extra(int t);
int quest_for_item(int npc,int itm);
int quest_rank_check(int t,int co,int *lo,int *hi);
int wp2h_chance(int cn,int axe);
int wields_2h(int cn,int axe);
void meta_stats(int cn,int *val,unsigned char *show);
void meta_spells(int cn,int *val,unsigned char *show);
int set_pieces(int cn,int set);
int set_of_temp(int t);
int merch_load(void);
int trial_load(void);		// trial.c
void trial_tick(void);
void trial_login(int cn);
int trial_death(int cn);
void trial_kill(int co);
int trial_inside(int cn);
int rank_points(int rank);		// tier.c: the exp a rank begins with
int use_trial_shrine(int cn,int in);
void fx_forget_body(int co);	// svr_effect.c
int use_trial_thing(int cn,int in);
// altar.c
void bonus_offer(int cn,int level,int stars,int purple);
void do_trial(int cn,char *what);	// trial.c
int trial_dry(int cn);
int bonus_waiting(int cn);
int bonus_tip(int in,char lines[3][60]);
int altar_show(int cn,int at,int x,int y,int stars);
void altar_tick(void);
int altar_client(int cn);
void altar_line(int cn,int type,int id,int group,int sprite,char *format,...) __attribute__ ((format(printf,6,7)));
void altar_forget(int cn);
void do_altar(int cn,char *a1,char *a2,char *a3);
int use_rune(int cn,int in);
void bonus_again(int in,unsigned int b1,unsigned int b2);
int stat_size(int s,int level);		// tier.c
void trial_status(void (*out)(char *format,...),char *what,int s);
int trial_build(int s,int seed,int th,void (*out)(char *format,...));
int recipe_load(void);
int recipe_try(int cn,int in);
int use_needs_ok(int cn,int in);
int merch_kinds(int co);
int merch_buys(int co,int in);
int merch_sell_price(int cn,int co,int in);
int merch_buy_price(int cn,int co,int in);
void merch_fill(int cn,int co);
void merch_leave(int cn,int co);
void merch_look(int cn,int co);
int merch_take(int cn,int co,int nr);
void merch_sell(int cn,int co);
int merch_remorse(int cn,int in);
int weapon_special_bonus(int cn);
int gc_staff(int cn);
int stack_kind(int in);
int stack_count(int in);
int stack_same(int a,int b);
int stack_merge(int dst,int src);
int stack_split(int in,int k);
int stack_use_one(int in);
int stack_into_backpack(int cn,int in);
int bounty_item(int itm);
int get_free_item(void);
int is_nolab_item(int in);

/* waypoint.c */
int wp_load(void);
int wp_count(void);
int wp_item_sprite(int cn,int in);
int use_waypoint(int cn,int in);
void plr_cmd_waypoint(int nr);
void wp_console_list(void (*out)(char *format,...));
void wp_console_found(int co,char *what,void (*out)(char *format,...));
int god_reset_player(int co,char *why,int len);
int god_delete_player(int co,char *why,int len);
int god_restore_player(char *file,char *why,int len);
void god_deleted_list(char *out,int len);
int god_cleanup_new(int dry,char *out,int len);
void tick_cleanup(int hour);
int zone_has(const char *name,int x,int y);
void clear_kill(int cn,int co);
void do_areas(int cn);
void kq_kill(int cn,int co);
void do_kills(int cn);
int kq_test_kill(int co,int t);
int kq_test_time(int co,int mins);
int clear_test(int co,int t);
int zone_count(void);
int zone_boxes(void);

// --- path.c ---
int init_node(void);

// --- ccp ---
void ccp_driver(int cn);
void ccp_msg(int cn,int type,int dat1,int dat2,int dat3,int dat4);
void ccp_shout(int cn,int co,char *text);
void ccp_tell(int cn,int co,char *text);

// help.c (MyV2, Nov 27): the Godot client's Help window
extern int help_capture_cn,help_rows;
void plr_cmd_help(int nr);
void help_cells(int font,int n,const char **cells);
void help_capture_line(int font,const char *text);
void help_weapons(int cn,int type);
void help_rings(int cn,int type);
void help_belts(int cn,int type);
void help_amulets(int cn,int type);
void help_heading(int col,int right,int width,const char *title);
void help_subtab(int arg,const char *name);
void help_picture(int col,int sprite,const char *caption,const char *value);
void help_stat(int group,int font,const char *label,const char *value);
void help_item(int t);
void do_info_armor(int cn);
void do_info_moddedarmor(int cn);
void do_info_rings(int cn);
void do_info_belt(int cn);
void do_info_specialw(int cn);
void do_info_specialarmor(int cn);
void do_help(int cn,char *topic);
void do_quest(int cn,char *a,char *b);
