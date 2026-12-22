-- Iron Man 3830 "Oanh tạc bom hạt nhân": dim, zoom on the hero, dive, 3 hits, big shake (behavior tree).
local skill = {
  tree = {"Sequence",
    {"Parallel",
      {"Dim", alpha = 150, frames = 6},
      {"Camera", zoom = 1.15, focus = "self", frames = 6},
    },
    {"Anim", section = "qianjin", rhythm = 0, frames = 4},
    {"Move", to = "target", offset = {-301, 0}, frames = 4},
    {"Parallel",
      {"Anim", section = "gongji4", untilEnd = true},
      {"Sequence",
        {"Wait", frames = 30}, {"Camera", zoom = 1, focus = "self", frames = 8},
        {"Wait", frames = 12}, {"Hit"}, {"Shake", strength = 14, frames = 3, times = 2},
        {"Wait", frames = 3}, {"Hit"}, {"Shake", strength = 18, frames = 3, times = 2},
        {"Wait", frames = 3}, {"Hit"}, {"Flash"}, {"Shake", strength = 24, frames = 6, times = 3},
      },
    },
    {"Dim", alpha = 0, frames = 6},
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
