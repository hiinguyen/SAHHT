-- Iron Man 3820 "Giáp sắt": armor up in place with sparks (behavior tree, no hit).
local skill = {
  tree = {"Parallel",
    {"Anim", section = "gongji3", untilEnd = true},
    {"Sequence",
      {"Wait", frames = 16},
      {"Particle", file = "particle_fly_up", at = "self", offset = {0, 40}, frames = 15},
    },
  },
  skillCallFunc = function(self, battleSkill, battleTable)
    require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
  end,
}
return skill
