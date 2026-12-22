-- Iron Man 3810 "Súng máy càn quét": step in, machine-gun burst of 7 hits (behavior tree).
local skill = {
  tree = {"Sequence",
    {"Anim", section = "qianjin", rhythm = 0, frames = 4},
    {"Move", to = "target", offset = {-350, 0}, frames = 4},
    {"Parallel",
      {"Anim", section = "gongji2", untilEnd = true},
      {"Sequence",
        {"Wait", frames = 26}, {"Shake", strength = 6, frames = 2, times = 1},
        {"Wait", frames = 6}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 4}, {"Hit"},
        {"Wait", frames = 3}, {"Hit"}, {"Shake", strength = 12, frames = 4, times = 2},
      },
    },
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
